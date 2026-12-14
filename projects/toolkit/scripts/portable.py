"""Build an offline Python application from an explicit list of runtime files."""

import argparse
import hashlib
import io
import zipfile
from pathlib import Path

FILES = (
    "cg.py",
    "layout.py",
    "maintain.py",
    "team.py",
    "briefing.py",
    "mirror.py",
    "panel.py",
    "desktop.py",
    "intake.py",
    "onboarding.py",
    "overview.py",
    "overview.html",
    "desk.py",
    "bridge.py",
    "decide.py",
    "authority.py",
    "guard.py",
    "receive.py",
    "receipt.py",
    "results.py",
)
MAIN = """import runpy
import sys

if len(sys.argv)==1:
    sys.exit("python -I -X utf8 cg.pyz board --repo PATH")
command=sys.argv[1]
if command in ("layout","maintain","mirror","panel","team","intake","desk","bridge","receipt","decide","results","authority","guard"):
    del sys.argv[1]
else:
    command="cg"
runpy.run_module(command,run_name="__main__")
"""


def build(dest):
    root = Path(__file__).resolve().parent
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as bundle:
        for name in ("__main__.py", *FILES):
            text = (
                MAIN
                if name == "__main__.py"
                else (root / name).read_text(encoding="utf8")
            )
            if name.endswith(".py"):
                compile(text, name, "exec")
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, text.encode())
    payload = data.getvalue()
    with dest.open("xb") as f:
        f.write(payload)
    return hashlib.sha256(payload).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(build(args.output))
