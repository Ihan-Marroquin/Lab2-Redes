const net = require("node:net");
const readline = require("node:readline/promises");
const { stdin, stdout } = require("node:process");

const CRC32_POLYNOMIAL = "100000100110000010001110110110111";
const HAMMING_DATA_POSITIONS = [3, 5, 6, 7, 9, 10, 11, 12];
const HAMMING_PARITY_POSITIONS = [1, 2, 4, 8];

function textToBits(message) {
  for (const character of message) {
    if (character.codePointAt(0) > 127) {
      throw new Error("El mensaje debe contener únicamente caracteres ASCII.");
    }
  }

  return [...Buffer.from(message, "ascii")]
    .map((byte) => byte.toString(2).padStart(8, "0"))
    .join("");
}

function hammingEncode(dataBits) {
  if (dataBits.length % 8 !== 0) {
    throw new Error("Hamming requiere bloques completos de 8 bits.");
  }

  let encoded = "";
  for (let offset = 0; offset < dataBits.length; offset += 8) {
    const block = dataBits.slice(offset, offset + 8);
    const codeword = new Array(13).fill(0);

    HAMMING_DATA_POSITIONS.forEach((position, index) => {
      codeword[position] = Number(block[index]);
    });

    for (const parityPosition of HAMMING_PARITY_POSITIONS) {
      let parity = 0;
      for (let position = 1; position <= 12; position += 1) {
        if (position !== parityPosition && (position & parityPosition) !== 0) {
          parity ^= codeword[position];
        }
      }
      codeword[parityPosition] = parity;
    }

    encoded += codeword.slice(1).join("");
  }
  return encoded;
}

function divideModulo2(bits, polynomial = CRC32_POLYNOMIAL) {
  const work = [...bits].map(Number);
  const divisor = [...polynomial].map(Number);

  for (let start = 0; start <= work.length - divisor.length; start += 1) {
    if (work[start] === 0) continue;
    for (let index = 0; index < divisor.length; index += 1) {
      work[start + index] ^= divisor[index];
    }
  }

  return work.slice(-(divisor.length - 1)).join("");
}

function crc32Encode(dataBits) {
  const padded = `${dataBits}${"0".repeat(32)}`;
  return `${dataBits}${divideModulo2(padded)}`;
}

function calculateIntegrity(dataBits, algorithm) {
  if (algorithm === "hamming") return hammingEncode(dataBits);
  if (algorithm === "crc32") return crc32Encode(dataBits);
  throw new Error(`Algoritmo no soportado: ${algorithm}`);
}

function seededRandom(seed) {
  let state = seed >>> 0;
  return () => {
    state += 0x6d2b79f5;
    let value = state;
    value = Math.imul(value ^ (value >>> 15), value | 1);
    value ^= value + Math.imul(value ^ (value >>> 7), value | 61);
    return ((value ^ (value >>> 14)) >>> 0) / 4294967296;
  };
}

function applyNoise(frameBits, errorRate, forcedPositions = [], seed = Date.now()) {
  if (errorRate < 0 || errorRate > 1) {
    throw new Error("La probabilidad de error debe estar entre 0 y 1.");
  }

  const forced = new Set(forcedPositions);
  for (const position of forced) {
    if (!Number.isInteger(position) || position < 1 || position > frameBits.length) {
      throw new Error(`La posición ${position} está fuera de la trama.`);
    }
  }

  const random = seededRandom(seed);
  const noisyBits = [...frameBits];
  const flippedPositions = [];

  for (let index = 0; index < noisyBits.length; index += 1) {
    if (forced.has(index + 1) || random() < errorRate) {
      noisyBits[index] = noisyBits[index] === "0" ? "1" : "0";
      flippedPositions.push(index + 1);
    }
  }

  return { noisyBits: noisyBits.join(""), flippedPositions };
}

class ApplicationLayer {
  static async requestMessage(options) {
    if (options.message && options.algorithm) return options;

    const terminal = readline.createInterface({ input: stdin, output: stdout });
    try {
      const message = options.message || (await terminal.question("Mensaje ASCII: "));
      const selected = options.algorithm || (await terminal.question("Algoritmo (hamming/crc32): "));
      const algorithm = selected.trim().toLowerCase();
      return { ...options, message, algorithm };
    } finally {
      terminal.close();
    }
  }

  static showMessage(result) {
    console.log("\n--- Resultado del receptor ---");
    console.log(`Estado: ${result.status}`);
    console.log(`Integridad: ${result.integrity ? "válida" : "inválida"}`);
    if (result.message !== null && result.message !== undefined) {
      console.log(`Mensaje recibido: ${result.message}`);
    }
    if (result.correctedPositions?.length) {
      console.log(`Posiciones corregidas: ${result.correctedPositions.join(", ")}`);
    }
    if (result.detail) console.log(`Detalle: ${result.detail}`);
  }
}

class PresentationLayer {
  static encodeMessage(message) {
    return textToBits(message);
  }
}

class LinkLayer {
  static calculateIntegrity(dataBits, algorithm) {
    return calculateIntegrity(dataBits, algorithm);
  }
}

class NoiseLayer {
  static applyNoise(frameBits, errorRate, forcedPositions, seed) {
    return applyNoise(frameBits, errorRate, forcedPositions, seed);
  }
}

class TransmissionLayer {
  static sendInformation(packet, host, port, timeoutMs = 5000) {
    return new Promise((resolve, reject) => {
      const client = net.createConnection({ host, port });
      let response = "";
      let settled = false;

      const finishWithError = (error) => {
        if (settled) return;
        settled = true;
        client.destroy();
        reject(error);
      };

      client.setTimeout(timeoutMs, () => finishWithError(new Error("El receptor no respondió a tiempo.")));
      client.on("connect", () => client.write(`${JSON.stringify(packet)}\n`));
      client.on("data", (chunk) => {
        response += chunk.toString("utf8");
        const newline = response.indexOf("\n");
        if (newline === -1 || settled) return;
        settled = true;
        client.end();
        try {
          resolve(JSON.parse(response.slice(0, newline)));
        } catch (error) {
          reject(new Error(`Respuesta inválida del receptor: ${error.message}`));
        }
      });
      client.on("error", finishWithError);
    });
  }
}

function parseArguments(argv) {
  const options = {
    host: "127.0.0.1",
    port: 5050,
    errorRate: 0,
    forcedPositions: [],
    seed: Date.now() >>> 0,
    dryRun: false,
    json: false,
  };

  for (let index = 0; index < argv.length; index += 1) {
    const argument = argv[index];
    const nextValue = () => {
      index += 1;
      if (index >= argv.length) throw new Error(`Falta el valor de ${argument}.`);
      return argv[index];
    };

    if (argument === "--message") options.message = nextValue();
    else if (argument === "--algorithm") options.algorithm = nextValue().toLowerCase();
    else if (argument === "--host") options.host = nextValue();
    else if (argument === "--port") options.port = Number(nextValue());
    else if (argument === "--error-rate") options.errorRate = Number(nextValue());
    else if (argument === "--seed") options.seed = Number(nextValue()) >>> 0;
    else if (argument === "--flip") {
      const value = nextValue().trim();
      options.forcedPositions = value ? value.split(",").map((item) => Number(item.trim())) : [];
    } else if (argument === "--dry-run") options.dryRun = true;
    else if (argument === "--json") options.json = true;
    else if (argument === "--help" || argument === "-h") options.help = true;
    else throw new Error(`Argumento desconocido: ${argument}`);
  }

  return options;
}

function usage() {
  return [
    "Uso: node sender.js [opciones]",
    "  --message TEXTO          Mensaje ASCII",
    "  --algorithm ALGORITMO    hamming o crc32",
    "  --error-rate VALOR       Probabilidad por bit (0 a 1)",
    "  --flip POSICIONES        Bits a invertir, base 1 (ej. 3,9)",
    "  --host HOST              Receptor (127.0.0.1 por defecto)",
    "  --port PUERTO            Puerto TCP (5050 por defecto)",
    "  --seed ENTERO            Semilla para repetir el ruido",
    "  --dry-run                Construye la trama sin enviarla",
    "  --json                    Salida JSON para pruebas",
  ].join("\n");
}

async function main(argv = process.argv.slice(2)) {
  let options = parseArguments(argv);
  if (options.help) {
    console.log(usage());
    return;
  }

  options = await ApplicationLayer.requestMessage(options);
  if (!["hamming", "crc32"].includes(options.algorithm)) {
    throw new Error("El algoritmo debe ser hamming o crc32.");
  }

  const dataBits = PresentationLayer.encodeMessage(options.message);
  const encodedFrame = LinkLayer.calculateIntegrity(dataBits, options.algorithm);
  const { noisyBits, flippedPositions } = NoiseLayer.applyNoise(
    encodedFrame,
    options.errorRate,
    options.forcedPositions,
    options.seed,
  );

  const packet = {
    version: 1,
    algorithm: options.algorithm,
    dataLength: dataBits.length,
    frame: noisyBits,
  };
  const overheadBits = encodedFrame.length - dataBits.length;
  const summary = {
    message: options.message,
    algorithm: options.algorithm,
    dataBits,
    encodedFrame,
    noisyFrame: noisyBits,
    flippedPositions,
    overheadBits,
    overheadPercent: dataBits.length === 0 ? 0 : (overheadBits / dataBits.length) * 100,
    packet,
  };

  if (options.dryRun) {
    if (options.json) console.log(JSON.stringify(summary));
    else printTransmissionSummary(summary, options.errorRate);
    return summary;
  }

  const response = await TransmissionLayer.sendInformation(packet, options.host, options.port);
  const result = { ...summary, response };
  if (options.json) console.log(JSON.stringify(result));
  else {
    printTransmissionSummary(summary, options.errorRate);
    ApplicationLayer.showMessage(response);
  }
  return result;
}

function previewBits(bits, maxLength = 96) {
  if (bits.length <= maxLength) return bits;
  return `${bits.slice(0, maxLength)}... (${bits.length} bits)`;
}

function printTransmissionSummary(summary, errorRate) {
  console.log("--- Emisor ---");
  console.log(`Mensaje: ${summary.message}`);
  console.log(`Algoritmo: ${summary.algorithm}`);
  console.log(`ASCII binario: ${previewBits(summary.dataBits)}`);
  console.log(`Trama protegida: ${previewBits(summary.encodedFrame)}`);
  console.log(`Probabilidad de error: ${errorRate}`);
  console.log(`Bits modificados: ${summary.flippedPositions.length ? summary.flippedPositions.join(", ") : "ninguno"}`);
  console.log(`Overhead: ${summary.overheadBits} bits (${summary.overheadPercent.toFixed(2)}%)`);
}

if (require.main === module) {
  main().catch((error) => {
    console.error(`Error: ${error.message}`);
    process.exitCode = 1;
  });
}

module.exports = {
  CRC32_POLYNOMIAL,
  ApplicationLayer,
  PresentationLayer,
  LinkLayer,
  NoiseLayer,
  TransmissionLayer,
  applyNoise,
  calculateIntegrity,
  crc32Encode,
  divideModulo2,
  hammingEncode,
  main,
  parseArguments,
  seededRandom,
  textToBits,
};
