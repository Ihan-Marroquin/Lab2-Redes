#!/usr/bin/env python3
import csv
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable
NODE = os.environ.get("NODE_BINARY", "node")
RESULTS = ROOT / "results"


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def execute(message: str, algorithm: str, flips: str, human_output: bool = False) -> tuple[dict | None, str, str]:
    port = free_port()
    receiver = subprocess.Popen(
        [PYTHON, str(ROOT / "receiver" / "receiver.py"), "--host", "127.0.0.1", "--port", str(port), "--once"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONUTF8": "1"},
    )
    time.sleep(0.2)

    command = [
        NODE,
        str(ROOT / "sender" / "sender.js"),
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--message",
        message,
        "--algorithm",
        algorithm,
        "--error-rate",
        "0",
        "--seed",
        "23108",
    ]
    if flips:
        command.extend(["--flip", flips])
    if not human_output:
        command.append("--json")

    try:
        sender = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=10)
        receiver_output, _ = receiver.communicate(timeout=10)
    finally:
        if receiver.poll() is None:
            receiver.kill()
            receiver.wait()

    if sender.returncode != 0:
        raise RuntimeError(sender.stderr or sender.stdout)
    parsed = None if human_output else json.loads(sender.stdout)
    return parsed, sender.stdout, receiver_output


def main() -> None:
    messages = [
        ("M1", "Redes"),
        ("M2", "Mensaje de enlace"),
        ("M3", "Laboratorio de deteccion y correccion de errores"),
    ]
    alterations = [("sin_error", ""), ("un_error", "3"), ("dos_errores_mismo_bloque", "3,5")]
    rows = []

    for message_id, message in messages:
        for algorithm in ("hamming", "crc32"):
            for scenario, flips in alterations:
                result, _, receiver_log = execute(message, algorithm, flips)
                assert result is not None
                response = result["response"]
                rows.append(
                    {
                        "message_id": message_id,
                        "message": message,
                        "message_bytes": len(message),
                        "algorithm": algorithm,
                        "scenario": scenario,
                        "forced_flips": flips or "ninguno",
                        "status": response["status"],
                        "integrity": response["integrity"],
                        "received_message": response.get("message"),
                        "correct_delivery": response.get("message") == message,
                        "overhead_bits": result["overheadBits"],
                        "overhead_percent": round(result["overheadPercent"], 2),
                        "detail": response["detail"],
                    }
                )

    RESULTS.mkdir(parents=True, exist_ok=True)
    csv_path = RESULTS / "scenario_results.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    json_path = RESULTS / "scenario_results.json"
    json_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")

    transcript_dir = RESULTS / "transcripts"
    transcript_dir.mkdir(parents=True, exist_ok=True)
    captures = [
        ("01_hamming_sin_error", "Redes", "hamming", ""),
        ("02_hamming_un_error", "Mensaje de enlace", "hamming", "3"),
        ("03_crc_un_error", "Mensaje de enlace", "crc32", "8"),
        ("04_hamming_dos_errores", "Redes", "hamming", "3,5"),
    ]
    for filename, message, algorithm, flips in captures:
        _, sender_output, receiver_output = execute(message, algorithm, flips, human_output=True)
        transcript = f"TERMINAL DEL EMISOR\n{sender_output.rstrip()}\n\nTERMINAL DEL RECEPTOR\n{receiver_output.rstrip()}\n"
        (transcript_dir / f"{filename}.txt").write_text(transcript, encoding="utf-8")

    print(f"Se guardaron {len(rows)} escenarios en {csv_path}.")
    print(f"Se guardaron {len(captures)} transcripciones en {transcript_dir}.")


if __name__ == "__main__":
    main()
