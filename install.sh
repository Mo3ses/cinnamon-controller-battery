#!/usr/bin/env bash
# Controller Battery — install the Cinnamon applet.
set -euo pipefail

UUID="controller-battery@mo3ses"
ROOT="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
SRC="$ROOT/$UUID"
DEST="${XDG_DATA_HOME:-$HOME/.local/share}/cinnamon/applets/$UUID"

if [ ! -d "$SRC" ]; then
    echo "Applet folder not found: $SRC" >&2
    exit 1
fi

mkdir -p "$(dirname "$DEST")"
rm -rf "$DEST"
cp -r "$SRC" "$DEST"
chmod +x "$DEST/reader.py"

if command -v gsettings >/dev/null 2>&1; then
    python3 - "$UUID" <<'PY'
import ast
import subprocess
import sys

uuid = sys.argv[1]


def gsettings(*args):
    return subprocess.run(
        ["gsettings", *args], capture_output=True, text=True, check=True
    ).stdout.strip()


try:
    items = ast.literal_eval(gsettings("get", "org.cinnamon", "enabled-applets"))
except Exception:
    sys.exit(0)

if any(f":{uuid}:" in item for item in items):
    print("Already on the panel.")
    sys.exit(0)

right = sorted(
    (i for i in items if i.startswith("panel1:right:")),
    key=lambda s: int(s.split(":")[2]),
)
left = [i for i in items if not i.startswith("panel1:right:")]
instance = max((int(i.split(":")[4]) for i in right), default=0) + 1

# Put it right before the power applet (or at the end of the right side).
at = next(
    (n for n, i in enumerate(right) if i.split(":")[3] == "power@cinnamon.org"),
    len(right),
)
ordered = right[:at] + [f"panel1:right:0:{uuid}:{instance}"] + right[at:]
new_right = []
for n, item in enumerate(ordered):
    p = item.split(":")
    new_right.append(f"panel1:right:{n}:{p[3]}:{p[4]}")

value = "[" + ", ".join("'" + i + "'" for i in left + new_right) + "]"
try:
    gsettings("set", "org.cinnamon", "enabled-applets", value)
    print("Added to the panel right before the power applet.")
except Exception as e:
    print("Could not add to the panel automatically:", e)
PY
fi

echo "Installed to $DEST"
echo "If the applet does not show up, open System Settings > Applets or reload Cinnamon."
