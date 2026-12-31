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


if __name__ == "__main__":
    unittest.main()
