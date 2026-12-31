"""Run this on the exact file before it is uploaded anywhere, the browser upload included.

  python scripts/upload_precheck.py FILE

Exit 0 only when a QC report names this file's hash, every check in it is PASS and the owner approved it.
"""
from pathlib import Path
import sys

import qc
from studio import EPISODES


def main(video):
    try:
        folders = qc.check_upload(video, EPISODES)
    except (ValueError, OSError, KeyError) as e:
        print("DO NOT UPLOAD:", e, file=sys.stderr)
        return 1
    print("OK to upload:", Path(video).resolve(), "| checked in", ", ".join(f.name for f in folders))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
