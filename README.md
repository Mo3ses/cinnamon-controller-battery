# Controller Battery

A tiny Cinnamon panel applet that shows the battery percentage of your 8BitDo controller — right next to the Wi-Fi, sound, power and clock applets. It reads the level straight from `/dev/hidraw`, with no daemon and no configuration.

![Controller Battery in the Cinnamon panel](docs/panel.png)

*Português: [README.pt-BR.md](README.pt-BR.md)*

## Features

- Controller icon + battery percentage in the panel (the percentage can be turned off).
- Hover or click the applet: device name, percentage and whether it is charging.
- **Hides itself when no controller is connected** (configurable).
- Detects connect/disconnect automatically.
- Reads hidraw passively — does not interfere with games, Steam or SDL.
- English and Portuguese UI, following the system language.

## Requirements

- Cinnamon (tested on Cinnamon 6.8 / CachyOS; should work on Cinnamon 5+).
- `python3` (already present on Cinnamon systems).

## Supported devices

Confirmed on the **8BitDo Ultimate 2 Wireless** connected through its 2.4 GHz receiver in **DInput mode** (`2dc8:6012`). In that mode the controller sends a 34-byte input report `0x01` whose byte 14 carries the level: bits 0–6 = percentage (1–100), bit 7 = charging.

Other 8BitDo DInput controllers (Pro 2, Pro 3, Ultimate 2C, SN30 Pro, …) are reported to use the same field, but were not tested here.

Not supported: the receiver in XInput mode (`2dc8:310b`, different protocol) and Bluetooth. In those modes the applet stays hidden (or shows "No controller found" if auto-hide is off).

## Install

```bash
git clone https://github.com/Mo3ses/cinnamon-controller-battery.git
cd cinnamon-controller-battery
./install.sh
```

The script copies the applet to `~/.local/share/cinnamon/applets/controller-battery@mo3ses` and adds it to `panel1` right before the power applet. If it does not show up, open **System Settings → Applets** (or reload Cinnamon with `Alt+F2`, `r`, `Enter`).

Manual install: copy the `controller-battery@mo3ses` folder to `~/.local/share/cinnamon/applets/` and add **Controller Battery** from System Settings → Applets.

## Uninstall

```bash
./uninstall.sh
```

## Settings

Right-click the applet → *Configure* (or System Settings → Applets → Controller Battery):

| Setting | Default | What it does |
| --- | --- | --- |
| Show the percentage next to the icon | on | Turn off to show only the controller icon. |
| Hide the applet when no controller is connected | on | When off, the icon stays in the panel showing that no controller was found. |
| Icon | `input-gaming-symbolic` | Icon name from the current theme. |

## How it works

- `reader.py` finds the 8BitDo HID gamepad (`/sys/class/hidraw/*`, vendor `2dc8`, gamepad usage page) and opens its `/dev/hidraw*` node read-only. The controller streams at ~1000 reports/s, so the reader sleeps 0.25 s and drains the kernel buffer, keeping the last valid report. It prints one JSON line per state change (`{"connected": true, "device": "...", "percent": 78, "charging": false}`).
- The applet (`applet.js`) spawns the reader, reads its stdout, and updates the panel. If the reader dies, it restarts it after 3 seconds.

## Troubleshooting

Check that the receiver exposes a gamepad node:

```bash
grep -H HID_ID /sys/class/hidraw/hidraw*/device/uevent
# HID_ID=0003:00002DC8:00006012 → DInput gamepad (supported), 00006013 → idle receiver (controller off)
```

Run the reader by hand to see the live JSON lines:

```bash
python3 ~/.local/share/cinnamon/applets/controller-battery@mo3ses/reader.py
```

Errors from the applet show up in `~/.xsession-errors` (`grep controller-battery ~/.xsession-errors`).

Permissions: the node needs to be readable by your user. systemd-logind's default `uaccess` rules grant that to the user on the active seat; if you use a custom udev setup, add a rule for `SUBSYSTEM=="hidraw", ATTRS{idVendor}=="2dc8", TAG+="uaccess"`.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## License

[MIT](LICENSE)
