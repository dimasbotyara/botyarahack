"""Zip a platform-specific PyInstaller executable for a GitHub release."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import zipfile


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('platform', help='release platform label, e.g. linux-x86_64')
    parser.add_argument('version', help='version tag, e.g. v5.0.0')
    args = parser.parse_args()

    executable = Path('dist') / ('botyarahack.exe' if os.name == 'nt' else 'botyarahack')
    if not executable.is_file():
        parser.error(f'PyInstaller executable is missing: {executable}')

    archive = Path('dist') / f'botyarahack-{args.version}-{args.platform}.zip'
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as output:
        output.write(executable, arcname=executable.name)
    print(f'Created {archive} ({archive.stat().st_size} bytes)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
