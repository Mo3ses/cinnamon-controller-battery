#!/usr/bin/env python3
"""Read the battery of 8BitDo controllers straight from /dev/hidraw.

Two modes are supported:

* DInput (2dc8:6012, 2.4G receiver): the controller sends a 34-byte report 0x01
  whose byte 14 carries the level: bits 0-6 = percentage (1..100), bit 7 =
  charging. The reader sleeps SAMPLE_DELAY and drains the kernel buffer,
  keeping the last valid report.
* XInput (2dc8:310b, 2.4G receiver): the vendor collection (usage page 0xFF7A)
  answers a fixed query: 81 04 21 01 00 00 06 -> 02 04 04 00 21 01, byte 18 =
  percentage. The firmware only answers while the XInput reports are being
  drained, so the joystick/event node of the same device must stay open for
  the whole exchange (xpad polls while one is open).

The reader prints one JSON line whenever the state changes (plus a heartbeat
every 30 s) and talks to the applet through stdout.
"""
import glob
import json
import os
import select
import sys
import time

VENDOR = "2dc8"
DINPUT_PID = "6012"
XINPUT_PID = "310b"
REPORT_ID = 0x01
LEVEL_BYTE = 14
QUERY_XINPUT = b"\x81\x04\x21\x01\x00\x00\x06"
ANSWER_XINPUT = b"\x02\x04\x04\x00\x21\x01"
REPORT_SIZE = 64
SAMPLE_DELAY = 0.25
XINPUT_POLL = 30.0
HEARTBEAT = 30.0
RESCAN_DELAY = 2.0
SILENCE_LIMIT = 8.0


def emit(**data):
    sys.stdout.write(json.dumps(data, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _hidraw_nodes():
    """Yield (sysfs dir, /dev node, uevent info, report descriptor) for every hidraw node."""
    for sysdir in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        try:
            with open(os.path.join(sysdir, "device", "uevent"), encoding="utf-8", errors="replace") as fh:
                ev = fh.read()
        except OSError:
            continue
        info = dict(line.split("=", 1) for line in ev.splitlines() if "=" in line)
        try:
            with open(os.path.join(sysdir, "device", "report_descriptor"), "rb") as fh:
                desc = fh.read()
        except OSError:
            desc = b""
        yield sysdir, "/dev/" + os.path.basename(sysdir), info, desc


def _input_node(sysdir):
    """Joystick/event node of the same USB device, or None."""
    usb_dir = os.path.dirname(os.path.dirname(os.path.realpath(os.path.join(sysdir, "device"))))
    for pattern in ("/sys/class/input/js*", "/sys/class/input/event*"):
        for node in sorted(glob.glob(pattern)):
            real = os.path.realpath(os.path.join(node, "device"))
            if real.startswith(usb_dir + "/"):
                return "/dev/input/" + os.path.basename(node)
    return None


def find_devices():
    """Return the supported controllers found (DInput and XInput)."""
    dinput, xinput = [], []
    for sysdir, dev, info, desc in _hidraw_nodes():
        parts = info.get("HID_ID", "").lower().split(":")
        if len(parts) != 3 or not parts[1].endswith(VENDOR):
            continue
        pid = parts[2][-4:]
        name = info.get("HID_NAME", "Controller").strip() or "Controller"
        if pid == DINPUT_PID and desc.startswith(b"\x05\x01\x09\x05"):
            # Generic Desktop / Game Pad application collection
            dinput.append({"kind": "dinput", "path": dev, "name": name})
        elif pid == XINPUT_PID and desc.startswith(b"\x06\x7a\xff"):
            # vendor collection, usage page 0xFF7A
            xinput.append({"kind": "xinput", "path": dev, "name": name, "input": _input_node(sysdir)})
    return dinput + xinput


def parse_battery(data):
    """DInput report: return (percent, charging) or None when the report has no usable level."""
    if len(data) <= LEVEL_BYTE or data[0] != REPORT_ID:
        return None
    raw = data[LEVEL_BYTE]
    pct = raw & 0x7F
    if not 1 <= pct <= 100:
        return None
    return pct, bool(raw & 0x80)


def parse_pad_answer(data):
    """XInput query answer: return the percentage or None."""
    if not data.startswith(ANSWER_XINPUT) or len(data) <= 18:
        return None
    pct = data[18]
    return pct if 1 <= pct <= 100 else None


def query_xinput(path, input_node, timeout=0.5):
    """Send the fixed battery query and return the percentage, or None.

    The firmware only answers while the XInput reports are drained, so the
    joystick/event node of the same device stays open for the whole exchange.
    """
    input_fd = None
    fd = None
    try:
        if input_node:
            try:
                input_fd = os.open(input_node, os.O_RDONLY | os.O_NONBLOCK)
            except OSError:
                input_fd = None
        try:
            fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        except OSError:
            return None
        for _ in range(64):
            try:
                os.read(fd, REPORT_SIZE)
            except (BlockingIOError, OSError):
                break
        try:
            os.write(fd, QUERY_XINPUT.ljust(REPORT_SIZE, b"\x00"))
        except OSError:
            return None
        deadline = time.monotonic() + timeout
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                return None
            ready, _, _ = select.select([fd], [], [], left)
            if not ready:
                return None
            try:
                data = os.read(fd, REPORT_SIZE)
            except BlockingIOError:
                continue
            except OSError:
                return None
            got = parse_pad_answer(data)
            if got is not None:
                return got
    finally:
        if fd is not None:
            os.close(fd)
        if input_fd is not None:
            os.close(input_fd)


def run_dinput(dev):
    """Stream the DInput reports until the device goes away."""
    name = dev["name"]
    try:
        fd = os.open(dev["path"], os.O_RDONLY | os.O_NONBLOCK)
    except OSError:
        return
    last = None
    last_emit = 0.0
    last_report = time.monotonic()
    try:
        while True:
            time.sleep(SAMPLE_DELAY)
            if not os.path.exists(dev["path"]):
                return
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
                return
            now = time.monotonic()
            if latest is not None:
                last_report = now
                if latest != last or now - last_emit >= HEARTBEAT:
                    last = latest
                    last_emit = now
                    emit(connected=True, device=name, percent=latest[0], charging=latest[1])
            elif now - last_report > SILENCE_LIMIT:
                return
    finally:
        os.close(fd)


def run_xinput(dev):
    """Query the battery periodically until the device stops answering."""
    name = dev["name"]
    last = None
    last_emit = 0.0
    misses = 0
    while True:
        if not os.path.exists(dev["path"]):
            return
        pct = query_xinput(dev["path"], dev["input"])
        now = time.monotonic()
        if pct is None:
            misses += 1
            if misses >= 3:
                return
        else:
            misses = 0
            if pct != last or now - last_emit >= HEARTBEAT:
                last = pct
                last_emit = now
                emit(connected=True, device=name, percent=pct, charging=False)
        time.sleep(XINPUT_POLL)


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
        announced_off = False
        dev = devs[0]
        if dev["kind"] == "dinput":
            run_dinput(dev)
        else:
            run_xinput(dev)
        emit(connected=False)
        time.sleep(RESCAN_DELAY)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
