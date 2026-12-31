#!/usr/bin/env bash
# Controller Battery — remove the Cinnamon applet.
set -euo pipefail

UUID="controller-battery@mo3ses"
DEST="${XDG_DATA_HOME:-$HOME/.local/share}/cinnamon/applets/$UUID"

rm -rf "$DEST"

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

kept = [i for i in items if f":{uuid}:" not in i]
if kept == items:
    sys.exit(0)

order = 0
out = []
for item in kept:
    if item.startswith("panel1:right:"):
        p = item.split(":")
        out.append(f"panel1:right:{order}:{p[3]}:{p[4]}")
        order += 1
    else:
        out.append(item)

value = "[" + ", ".join("'" + i + "'" for i in out) + "]"
try:
    gsettings("set", "org.cinnamon", "enabled-applets", value)
    print("Removed from the panel.")
except Exception as e:
    print("Could not update the panel automatically:", e)
PY
fi

echo "Removed $DEST"
