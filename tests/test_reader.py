import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
READER = ROOT / "controller-battery@mo3ses" / "reader.py"

spec = importlib.util.spec_from_file_location("reader", READER)
reader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reader)

# Real report captured from an 8BitDo Ultimate 2 Wireless (2dc8:6012, DInput).
SAMPLE = bytes.fromhex("010f7f7f7f7f0000000000000000529afe22003d100200fffff4ff00000000000000")

# Real answer captured from the same controller in XInput mode (2dc8:310b):
# fixed query 81 04 21 01 00 00 06 -> answer starts 02 04 04 00 21 01, byte 18 = 78 %.
XINPUT_ANSWER = bytes.fromhex("0204040021010600000000000000000000004e6d0000000300000000000000000000000000000000000000000000000000000000000000000000000000000000")


class ParseBatteryTest(unittest.TestCase):
    def test_reads_percent_from_byte_14(self):
        self.assertEqual(reader.parse_battery(SAMPLE), (82, False))

    def test_reads_charging_bit(self):
        charging = bytearray(SAMPLE)
        charging[14] |= 0x80
        self.assertEqual(reader.parse_battery(bytes(charging)), (82, True))

    def test_ignores_other_reports(self):
        other = bytearray(SAMPLE)
        other[0] = 0x04
        self.assertIsNone(reader.parse_battery(bytes(other)))

    def test_ignores_short_reports(self):
        self.assertIsNone(reader.parse_battery(SAMPLE[:10]))

    def test_ignores_zero_and_out_of_range(self):
        for raw in (0, 101, 127):
            data = bytearray(SAMPLE)
            data[14] = raw
            self.assertIsNone(reader.parse_battery(bytes(data)))


class ParsePadAnswerTest(unittest.TestCase):
    def test_reads_percent_from_byte_18(self):
        self.assertEqual(reader.parse_pad_answer(XINPUT_ANSWER), 78)

    def test_ignores_other_reports(self):
        other = bytearray(XINPUT_ANSWER)
        other[0] = 0x03
        self.assertIsNone(reader.parse_pad_answer(bytes(other)))

    def test_ignores_short_reports(self):
        self.assertIsNone(reader.parse_pad_answer(XINPUT_ANSWER[:10]))

    def test_ignores_zero_and_out_of_range(self):
        for raw in (0, 101):
            data = bytearray(XINPUT_ANSWER)
            data[18] = raw
            self.assertIsNone(reader.parse_pad_answer(bytes(data)))


if __name__ == "__main__":
    unittest.main()
