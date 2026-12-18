import os
import sys
import subprocess
from pathlib import Path


def main():
    root = Path(__file__).resolve().parent
    server_path = root / "app" / "server.py"

    os.chdir(root)
    print(f"Starting Ocula Vision Engine from: {server_path}")
    cmd = [sys.executable, str(server_path)]
    subprocess.run(cmd)


if __name__ == "__main__":
    main()
