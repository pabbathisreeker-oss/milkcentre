"""CLI utility to generate an Argon2id password hash for .env (APP_PASSWORD_HASH)."""

from __future__ import annotations

import getpass
import sys

from argon2 import PasswordHasher


def main() -> int:
    print("=== DairyFlow Argon2id Password Hash Generator ===")
    password = getpass.getpass("Enter Admin password (min 8 characters): ")
    if len(password) < 8:
        print("Error: Password must be at least 8 characters.", file=sys.stderr)
        return 1

    confirm = getpass.getpass("Confirm Admin password: ")
    if password != confirm:
        print("Error: Passwords do not match.", file=sys.stderr)
        return 1

    ph = PasswordHasher()
    pw_hash = ph.hash(password)
    print("\nAdd this line to your .env file:")
    print(f"APP_PASSWORD_HASH={pw_hash}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
