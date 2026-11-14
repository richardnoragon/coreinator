"""Install the Chromium runtime used by Coreinator's HTML-to-PDF tool."""
import argparse
import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--with-system-deps", action="store_true", help="Also install Playwright's OS dependencies; may require administrator access")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    environment = dict(os.environ)
    environment.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(root / ".playwright"))
    command = [sys.executable, "-m", "playwright", "install", "--only-shell"]
    if args.with_system_deps:
        command.append("--with-deps")
    command.append("chromium")
    return subprocess.run(command, env=environment, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
