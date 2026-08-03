import unittest

from receiver.receiver import bits_to_text, divide_modulo2, hamming_decode, process_packet


POLYNOMIAL = "100000100110000010001110110110111"
DATA_POSITIONS = (3, 5, 6, 7, 9, 10, 11, 12)
PARITY_POSITIONS = (1, 2, 4, 8)


def text_to_bits(message: str) -> str:
    return "".join(f"{ord(character):08b}" for character in message)


def hamming_encode(data_bits: str) -> str:
    output = []
    for offset in range(0, len(data_bits), 8):
        codeword = [0] * 13
        for position, bit in zip(DATA_POSITIONS, data_bits[offset : offset + 8]):
            codeword[position] = int(bit)
        for parity_position in PARITY_POSITIONS:
            parity = 0
            for position in range(1, 13):
                if position != parity_position and position & parity_position:
                    parity ^= codeword[position]
            codeword[parity_position] = parity
        output.extend(str(codeword[position]) for position in range(1, 13))
    return "".join(output)


def crc_encode(data_bits: str) -> str:
    padded = data_bits + "0" * 32
    return data_bits + divide_modulo2(padded, POLYNOMIAL)


def flip(bits: str, position: int) -> str:
    index = position - 1
    value = "1" if bits[index] == "0" else "0"
    return bits[:index] + value + bits[index + 1 :]


class ReceiverTests(unittest.TestCase):
    def test_binary_to_ascii(self):
        self.assertEqual(bits_to_text(text_to_bits("Red")), "Red")

    def test_hamming_without_errors(self):
        frame = hamming_encode(text_to_bits("A"))
        result = hamming_decode(frame)
        self.assertTrue(result.valid)
        self.assertEqual(result.data_bits, text_to_bits("A"))
        self.assertEqual(result.corrected_positions, [])

    def test_hamming_corrects_one_bit(self):
        frame = flip(hamming_encode(text_to_bits("A")), 7)
        result = hamming_decode(frame)
        self.assertTrue(result.valid)
        self.assertEqual(result.data_bits, text_to_bits("A"))
        self.assertEqual(result.corrected_positions, [7])

    def test_crc_accepts_intact_frame(self):
        frame = crc_encode(text_to_bits("A"))
        self.assertEqual(divide_modulo2(frame), "0" * 32)

    def test_crc_rejects_changed_frame(self):
        frame = flip(crc_encode(text_to_bits("A")), 5)
        packet = {"version": 1, "algorithm": "crc32", "dataLength": 8, "frame": frame}
        result = process_packet(packet)
        self.assertEqual(result["status"], "error")
        self.assertFalse(result["integrity"])
        self.assertIsNone(result["message"])

    def test_packet_hamming_correction(self):
        bits = text_to_bits("Lab")
        frame = flip(hamming_encode(bits), 13)
        packet = {"version": 1, "algorithm": "hamming", "dataLength": len(bits), "frame": frame}
        result = process_packet(packet)
        self.assertEqual(result["status"], "corrected")
        self.assertEqual(result["message"], "Lab")


if __name__ == "__main__":
    unittest.main()
