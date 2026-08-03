import json
import os
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable
NODE = os.environ.get("NODE_BINARY", "node")


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def run_scenario(message: str, algorithm: str, flips: str = "") -> tuple[dict, str]:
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
        "2026",
        "--json",
    ]
    if flips:
        command.extend(["--flip", flips])

    try:
        sender = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=10)
        receiver_output, _ = receiver.communicate(timeout=10)
    finally:
        if receiver.poll() is None:
            receiver.kill()
            receiver.wait()

    if sender.returncode != 0:
        raise AssertionError(sender.stderr or sender.stdout)
    return json.loads(sender.stdout), receiver_output


class IntegrationTests(unittest.TestCase):
    def test_hamming_without_error(self):
        result, _ = run_scenario("Redes", "hamming")
        self.assertEqual(result["response"]["status"], "ok")
        self.assertEqual(result["response"]["message"], "Redes")

    def test_hamming_corrects_one_error(self):
        result, _ = run_scenario("Mensaje", "hamming", "3")
        self.assertEqual(result["response"]["status"], "corrected")
        self.assertEqual(result["response"]["message"], "Mensaje")

    def test_crc_without_error(self):
        result, _ = run_scenario("Laboratorio", "crc32")
        self.assertEqual(result["response"]["status"], "ok")
        self.assertEqual(result["response"]["message"], "Laboratorio")

    def test_crc_detects_error(self):
        result, _ = run_scenario("Trama", "crc32", "8")
        self.assertEqual(result["response"]["status"], "error")
        self.assertFalse(result["response"]["integrity"])


if __name__ == "__main__":
    unittest.main()
