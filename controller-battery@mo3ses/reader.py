#!/usr/bin/env python3
"""Read the battery of 8BitDo controllers (DInput mode) straight from /dev/hidraw.

Report 0x01 (34 bytes) carries the level in byte 14: bits 0-6 = percentage
(1..100) and bit 7 = charging. The reader prints one JSON line whenever the
state changes (plus a heartbeat every 30 s) and talks to the applet through
stdout.

The controller streams at ~1000 reports/s, so instead of waking up for every
report the reader sleeps SAMPLE_DELAY and drains the kernel buffer, keeping
the last valid report.
"""
import glob
import json
import os
import sys
import time

VENDOR = "2dc8"
REPORT_ID = 0x01
LEVEL_BYTE = 14
SAMPLE_DELAY = 0.25
HEARTBEAT = 30.0
RESCAN_DELAY = 2.0
SILENCE_LIMIT = 8.0


def emit(**data):
    sys.stdout.write(json.dumps(data, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def find_devices():
    """Return [(/dev/hidrawN, name)] for the vendor 2DC8 hidraw nodes that are gamepads."""
    found = []
    for sysdir in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        try:
            with open(os.path.join(sysdir, "device", "uevent"), encoding="utf-8", errors="replace") as fh:
                ev = fh.read()
        except OSError:
            continue
        info = dict(line.split("=", 1) for line in ev.splitlines() if "=" in line)
        hid_id = info.get("HID_ID", "").lower().split(":")
        if len(hid_id) != 3 or not hid_id[1].endswith(VENDOR):
            continue
        try:
            with open(os.path.join(sysdir, "device", "report_descriptor"), "rb") as fh:
                desc = fh.read()
        except OSError:
            desc = b""
        # Application collection Usage Page 0x01 (Generic Desktop), Usage 0x05 (Game Pad)
        if desc and b"\x05\x01\x09\x05" not in desc:
            continue
        name = info.get("HID_NAME", "Controller").strip() or "Controller"
        found.append(("/dev/" + os.path.basename(sysdir), name))
    return found


def parse_battery(data):
    """Return (percent, charging) or None when the report has no usable level."""
    if len(data) <= LEVEL_BYTE or data[0] != REPORT_ID:
        return None
    raw = data[LEVEL_BYTE]
    pct = raw & 0x7F
    if not 1 <= pct <= 100:
        return None
    return pct, bool(raw & 0x80)


def main():
    announced_off = False
    while True:
        devs = find_devices()
        if not devs:
            if not announced_off:
                emit(connected=False)
                announced_off = True
            time.sleep(RESCAN_DELAY)
            continue
        dev, name = devs[0]
        try:
            fd = os.open(dev, os.O_RDONLY | os.O_NONBLOCK)
        except OSError:
            time.sleep(RESCAN_DELAY)
            continue
        announced_off = False
        last = None
        last_emit = 0.0
        last_report = time.monotonic()
        try:
            while True:
                time.sleep(SAMPLE_DELAY)
                if not os.path.exists(dev):
                    break
                latest = None
                gone = False
                for _ in range(512):
                    try:
                        data = os.read(fd, 4096)
                    except BlockingIOError:
                        break
                    except OSError:
                        gone = True
                        break
                    if not data:
                        gone = True
                        break
                    got = parse_battery(data)
                    if got is not None:
                        latest = got
                if gone:
                    break
                now = time.monotonic()
                if latest is not None:
                    last_report = now
                    if latest != last or now - last_emit >= HEARTBEAT:
                        last = latest
                        last_emit = now
                        emit(connected=True, device=name, percent=latest[0], charging=latest[1])
                elif now - last_report > SILENCE_LIMIT:
                    break
        finally:
            os.close(fd)
        emit(connected=False)
        time.sleep(RESCAN_DELAY)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
