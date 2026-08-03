const assert = require("node:assert/strict");
const {
  CRC32_POLYNOMIAL,
  applyNoise,
  crc32Encode,
  divideModulo2,
  hammingEncode,
  textToBits,
} = require("../sender/sender");

function hammingSyndrome(codeword) {
  let syndrome = 0;
  for (const parityPosition of [1, 2, 4, 8]) {
    let parity = 0;
    for (let position = 1; position <= 12; position += 1) {
      if ((position & parityPosition) !== 0) parity ^= Number(codeword[position - 1]);
    }
    if (parity) syndrome += parityPosition;
  }
  return syndrome;
}

assert.equal(textToBits("A"), "01000001");
assert.equal(textToBits("Red"), "010100100110010101100100");
assert.throws(() => textToBits("señal"), /ASCII/);

const hammingA = hammingEncode(textToBits("A"));
assert.equal(hammingA.length, 12);
assert.equal(hammingSyndrome(hammingA), 0);

const crcFrame = crc32Encode(textToBits("A"));
assert.equal(crcFrame.length, 40);
assert.equal(divideModulo2(crcFrame, CRC32_POLYNOMIAL), "0".repeat(32));

const noise = applyNoise("000000", 0, [2, 6], 123);
assert.equal(noise.noisyBits, "010001");
assert.deepEqual(noise.flippedPositions, [2, 6]);

console.log("Pruebas del emisor: OK");
