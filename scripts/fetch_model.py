"""Build step for hosts that clone without Git LFS: replace the model's pointer file with the real one.

The download is checked against the SHA-256 recorded in the committed pointer.
Does nothing if the real file is already present.
"""
import hashlib
import os
import re
import sys
import urllib.request
from pathlib import Path

MODEL = Path(__file__).resolve().parent.parent / "models" / "ocula.onnx"
REPOSITORY = "ridhivaishnav/OCULA-Eye-Disease-Detection"


def main() -> int:
    if MODEL.stat().st_size > 1024:
        print("Model file already present.")
        return 0
    match = re.search(r"oid sha256:([0-9a-f]{64})", MODEL.read_text())
    if not match:
        print("models/ocula.onnx is neither a model nor a Git LFS pointer.")
        return 1

    ref = os.environ.get("VERCEL_GIT_COMMIT_SHA") or "master"
    url = f"https://media.githubusercontent.com/media/{REPOSITORY}/{ref}/models/ocula.onnx"
    print(f"Downloading {url}")
    partial = MODEL.with_suffix(".part")
    digest = hashlib.sha256()
    with urllib.request.urlopen(url, timeout=60) as response, open(partial, "wb") as out:
        while chunk := response.read(1 << 20):
            digest.update(chunk)
            out.write(chunk)
    if digest.hexdigest() != match.group(1):
        partial.unlink()
        print("Checksum mismatch. The download was discarded.")
        return 1
    partial.replace(MODEL)
    print(f"Model ready ({MODEL.stat().st_size / 1e6:.0f} MB).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
