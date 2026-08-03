#!/usr/bin/env python3
import argparse
import csv
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from receiver.receiver import divide_modulo2, hamming_decode


POLYNOMIAL = "100000100110000010001110110110111"
DATA_POSITIONS = (3, 5, 6, 7, 9, 10, 11, 12)
PARITY_POSITIONS = (1, 2, 4, 8)


def text_to_bits(message: str) -> str:
    return "".join(f"{ord(character):08b}" for character in message)


def hamming_encode(bits: str) -> str:
    encoded = []
    for offset in range(0, len(bits), 8):
        codeword = [0] * 13
        for position, bit in zip(DATA_POSITIONS, bits[offset : offset + 8]):
            codeword[position] = int(bit)
        for parity_position in PARITY_POSITIONS:
            parity = 0
            for position in range(1, 13):
                if position != parity_position and position & parity_position:
                    parity ^= codeword[position]
            codeword[parity_position] = parity
        encoded.extend(str(codeword[position]) for position in range(1, 13))
    return "".join(encoded)


def crc_encode(bits: str) -> str:
    return bits + divide_modulo2(bits + "0" * 32, POLYNOMIAL)


def add_noise(frame: str, error_rate: float, rng: random.Random) -> tuple[str, int]:
    noisy = list(frame)
    flips = 0
    for index, bit in enumerate(noisy):
        if rng.random() < error_rate:
            noisy[index] = "1" if bit == "0" else "0"
            flips += 1
    return "".join(noisy), flips


def evaluate_hamming(noisy: str, original_bits: str) -> tuple[bool, bool, bool]:
    result = hamming_decode(noisy)
    if not result.valid:
        return False, False, False
    correct = result.data_bits[: len(original_bits)] == original_bits
    recovered = bool(result.corrected_positions) and correct
    return True, correct, recovered


def evaluate_crc(noisy: str, original_bits: str) -> tuple[bool, bool, bool]:
    accepted = divide_modulo2(noisy) == "0" * 32
    correct = accepted and noisy[: len(original_bits)] == original_bits
    return accepted, correct, False


def run(output: Path, trials: int, seed: int) -> None:
    sizes = [1, 8, 32, 128]
    error_rates = [0.0, 0.001, 0.005, 0.01, 0.02, 0.05]
    rows = []

    for algorithm in ("hamming", "crc32"):
        for size in sizes:
            message = ("REDES2026" * ((size // 9) + 1))[:size]
            original_bits = text_to_bits(message)
            frame = hamming_encode(original_bits) if algorithm == "hamming" else crc_encode(original_bits)
            overhead_bits = len(frame) - len(original_bits)

            for rate_index, error_rate in enumerate(error_rates):
                rng = random.Random(seed + size * 100 + rate_index * 10 + (0 if algorithm == "hamming" else 1))
                accepted_count = 0
                correct_count = 0
                recovered_count = 0
                corrupted_trials = 0
                total_flips = 0

                for _ in range(trials):
                    noisy, flips = add_noise(frame, error_rate, rng)
                    total_flips += flips
                    if flips:
                        corrupted_trials += 1

                    if algorithm == "hamming":
                        accepted, correct, recovered = evaluate_hamming(noisy, original_bits)
                    else:
                        accepted, correct, recovered = evaluate_crc(noisy, original_bits)

                    accepted_count += int(accepted)
                    correct_count += int(correct)
                    recovered_count += int(recovered)

                rejected_count = trials - accepted_count
                silent_corruption_count = accepted_count - correct_count
                rows.append(
                    {
                        "algorithm": algorithm,
                        "message_bytes": size,
                        "error_rate": error_rate,
                        "trials": trials,
                        "frame_bits": len(frame),
                        "overhead_bits": overhead_bits,
                        "overhead_percent": round(overhead_bits / len(original_bits) * 100, 4),
                        "average_flips": round(total_flips / trials, 4),
                        "corrupted_trials": corrupted_trials,
                        "accepted_percent": round(accepted_count / trials * 100, 4),
                        "correct_delivery_percent": round(correct_count / trials * 100, 4),
                        "recovered_percent": round(recovered_count / trials * 100, 4),
                        "rejected_percent": round(rejected_count / trials * 100, 4),
                        "silent_corruption_percent": round(silent_corruption_count / trials * 100, 4),
                    }
                )

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Benchmark guardado en {output} ({len(rows)} combinaciones, {trials} pruebas cada una).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark reproducible de Hamming y CRC-32")
    parser.add_argument("--output", type=Path, default=Path("results/benchmark_summary.csv"))
    parser.add_argument("--trials", type=int, default=400)
    parser.add_argument("--seed", type=int, default=23108)
    args = parser.parse_args()
    run(args.output, args.trials, args.seed)


if __name__ == "__main__":
    main()
