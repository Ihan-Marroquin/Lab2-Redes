#!/usr/bin/env python3
import argparse
import json
import socket
from dataclasses import dataclass
from typing import Any


CRC32_POLYNOMIAL = "100000100110000010001110110110111"
HAMMING_DATA_POSITIONS = (3, 5, 6, 7, 9, 10, 11, 12)
HAMMING_PARITY_POSITIONS = (1, 2, 4, 8)
MAX_PACKET_SIZE = 4 * 1024 * 1024


class FrameError(ValueError):
    pass


def ensure_bits(value: Any, field_name: str = "frame") -> str:
    if not isinstance(value, str) or any(bit not in "01" for bit in value):
        raise FrameError(f"El campo {field_name} debe ser una cadena binaria.")
    return value


def bits_to_text(bits: str) -> str:
    ensure_bits(bits, "data")
    if len(bits) % 8 != 0:
        raise FrameError("La información recibida no contiene bytes completos.")
    return "".join(chr(int(bits[index : index + 8], 2)) for index in range(0, len(bits), 8))


def divide_modulo2(bits: str, polynomial: str = CRC32_POLYNOMIAL) -> str:
    work = [int(bit) for bit in ensure_bits(bits)]
    divisor = [int(bit) for bit in polynomial]

    for start in range(len(work) - len(divisor) + 1):
        if work[start] == 0:
            continue
        for index, divisor_bit in enumerate(divisor):
            work[start + index] ^= divisor_bit

    return "".join(str(bit) for bit in work[-(len(divisor) - 1) :])


@dataclass
class HammingResult:
    data_bits: str
    corrected_positions: list[int]
    valid: bool
    detail: str


def hamming_decode(frame_bits: str) -> HammingResult:
    ensure_bits(frame_bits)
    if len(frame_bits) == 0 or len(frame_bits) % 12 != 0:
        raise FrameError("La trama Hamming debe contener bloques completos de 12 bits.")

    decoded = []
    corrected_positions = []
    invalid_syndromes = []

    for block_index in range(0, len(frame_bits), 12):
        block = [0] + [int(bit) for bit in frame_bits[block_index : block_index + 12]]
        syndrome = 0

        for parity_position in HAMMING_PARITY_POSITIONS:
            parity = 0
            for position in range(1, 13):
                if position & parity_position:
                    parity ^= block[position]
            if parity:
                syndrome += parity_position

        if syndrome:
            if syndrome > 12:
                invalid_syndromes.append(syndrome)
            else:
                block[syndrome] ^= 1
                corrected_positions.append(block_index + syndrome)

        decoded.extend(str(block[position]) for position in HAMMING_DATA_POSITIONS)

    if invalid_syndromes:
        return HammingResult(
            data_bits="".join(decoded),
            corrected_positions=corrected_positions,
            valid=False,
            detail=f"Síndrome fuera del bloque: {invalid_syndromes}.",
        )

    detail = "No se encontraron errores."
    if corrected_positions:
        detail = f"Se corrigieron {len(corrected_positions)} bloque(s) Hamming."
    return HammingResult("".join(decoded), corrected_positions, True, detail)


class PresentationLayer:
    @staticmethod
    def decode_message(data_bits: str) -> str:
        return bits_to_text(data_bits)


class LinkLayer:
    @staticmethod
    def verify_integrity(frame: str, algorithm: str) -> bool:
        if algorithm == "crc32":
            return len(frame) >= 32 and divide_modulo2(frame) == "0" * 32
        if algorithm == "hamming":
            return hamming_decode(frame).valid
        raise FrameError(f"Algoritmo no soportado: {algorithm}.")

    @staticmethod
    def correct_message(frame: str, algorithm: str) -> HammingResult:
        if algorithm != "hamming":
            raise FrameError("El algoritmo seleccionado no ofrece corrección.")
        return hamming_decode(frame)


class ApplicationLayer:
    @staticmethod
    def show_message(result: dict[str, Any]) -> None:
        status = result["status"].upper()
        message = result.get("message")
        print(f"[{status}] {result.get('detail', '')}", flush=True)
        if message is not None:
            print(f"Mensaje: {message}", flush=True)


def process_packet(packet: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(packet, dict):
        raise FrameError("El paquete recibido no es un objeto JSON.")
    if packet.get("version") != 1:
        raise FrameError("Versión de protocolo no soportada.")

    algorithm = str(packet.get("algorithm", "")).lower()
    frame = ensure_bits(packet.get("frame"))
    data_length = packet.get("dataLength")
    if not isinstance(data_length, int) or data_length < 0 or data_length % 8 != 0:
        raise FrameError("dataLength debe ser un entero múltiplo de 8.")

    if algorithm == "hamming":
        decoded = LinkLayer.correct_message(frame, algorithm)
        if not decoded.valid:
            return {
                "status": "error",
                "integrity": False,
                "algorithm": algorithm,
                "message": None,
                "correctedPositions": decoded.corrected_positions,
                "detail": decoded.detail,
            }
        if data_length > len(decoded.data_bits):
            raise FrameError("dataLength excede la información decodificada.")
        message = PresentationLayer.decode_message(decoded.data_bits[:data_length])
        return {
            "status": "corrected" if decoded.corrected_positions else "ok",
            "integrity": True,
            "algorithm": algorithm,
            "message": message,
            "correctedPositions": decoded.corrected_positions,
            "detail": decoded.detail,
        }

    if algorithm == "crc32":
        if len(frame) != data_length + 32:
            raise FrameError("La longitud de la trama CRC-32 no coincide con dataLength.")
        if not LinkLayer.verify_integrity(frame, algorithm):
            return {
                "status": "error",
                "integrity": False,
                "algorithm": algorithm,
                "message": None,
                "correctedPositions": [],
                "detail": "CRC-32 detectó una trama alterada; el mensaje fue descartado.",
            }
        message = PresentationLayer.decode_message(frame[:data_length])
        return {
            "status": "ok",
            "integrity": True,
            "algorithm": algorithm,
            "message": message,
            "correctedPositions": [],
            "detail": "El residuo CRC-32 fue cero.",
        }

    raise FrameError("El algoritmo debe ser hamming o crc32.")


class TransmissionLayer:
    def __init__(self, host: str, port: int, max_clients: int = 0, quiet: bool = False):
        self.host = host
        self.port = port
        self.max_clients = max_clients
        self.quiet = quiet

    @staticmethod
    def receive_information(connection: socket.socket) -> dict[str, Any]:
        data = bytearray()
        while b"\n" not in data:
            chunk = connection.recv(4096)
            if not chunk:
                break
            data.extend(chunk)
            if len(data) > MAX_PACKET_SIZE:
                raise FrameError("El paquete excede el tamaño permitido.")

        if not data:
            raise FrameError("No se recibió información.")
        line = bytes(data).split(b"\n", 1)[0]
        try:
            return json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise FrameError(f"JSON inválido: {error}") from error

    @staticmethod
    def send_response(connection: socket.socket, response: dict[str, Any]) -> None:
        connection.sendall((json.dumps(response, ensure_ascii=False) + "\n").encode("utf-8"))

    def serve(self) -> None:
        handled = 0
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            server.bind((self.host, self.port))
            server.listen()
            if not self.quiet:
                print(f"Receptor escuchando en {self.host}:{self.port}", flush=True)

            while self.max_clients == 0 or handled < self.max_clients:
                connection, address = server.accept()
                with connection:
                    try:
                        packet = self.receive_information(connection)
                        result = process_packet(packet)
                    except Exception as error:
                        result = {
                            "status": "error",
                            "integrity": False,
                            "algorithm": None,
                            "message": None,
                            "correctedPositions": [],
                            "detail": str(error),
                        }
                    self.send_response(connection, result)
                    if not self.quiet:
                        print(f"Conexión desde {address[0]}:{address[1]}", flush=True)
                        ApplicationLayer.show_message(result)
                handled += 1


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Receptor del Laboratorio 2")
    parser.add_argument("--host", default="0.0.0.0", help="Dirección de escucha")
    parser.add_argument("--port", type=int, default=5050, help="Puerto TCP")
    parser.add_argument("--once", action="store_true", help="Atender una conexión y finalizar")
    parser.add_argument("--max-clients", type=int, default=0, help="Cantidad de conexiones; 0 es ilimitado")
    parser.add_argument("--quiet", action="store_true", help="Ocultar mensajes de consola")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    max_clients = 1 if args.once else args.max_clients
    TransmissionLayer(args.host, args.port, max_clients, args.quiet).serve()


if __name__ == "__main__":
    main()
