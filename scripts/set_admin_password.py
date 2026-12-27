"""Set or change the OCULA admin password. Run: python scripts/set_admin_password.py"""
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db import init_db, set_admin_password


def main() -> int:
    init_db()
    print("Setting the password for the OCULA 'admin' account (typing is hidden).")
    password = getpass.getpass("New password: ")
    if password != getpass.getpass("Repeat password: "):
        print("Passwords do not match. Nothing was changed.")
        return 1
    try:
        set_admin_password(password)
    except ValueError as e:
        print(f"{e} Nothing was changed.")
        return 1
    print("Admin password saved. Any existing admin logins have been signed out.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
