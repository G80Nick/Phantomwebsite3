"""Run from cPanel Terminal, never expose this script as a web endpoint."""
import getpass
import hashlib
import json
import os
from pathlib import Path
import secrets

root = Path(__file__).resolve().parent
if root.name != "phantomapp":
    raise SystemExit("Run this from the phantomapp application directory.")
storage = root.parent / ".phantom-admin-data"
if storage.is_symlink():
    raise SystemExit("Unsafe storage path.")
storage.mkdir(mode=0o700, exist_ok=True)
storage.chmod(0o700)
config = storage / "config.json"
if config.exists():
    raise SystemExit("Admin is already configured. Do not overwrite the existing configuration.")
username = input("Admin username: ").strip()
if not username or len(username) > 100:
    raise SystemExit("Enter a username between 1 and 100 characters.")
password = getpass.getpass("Admin password (at least 14 characters): ")
if len(password) < 14 or len(password) > 256:
    raise SystemExit("Password must be 14–256 characters.")
if password != getpass.getpass("Repeat password: "):
    raise SystemExit("Passwords do not match.")
salt = secrets.token_bytes(32)
digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000)
data = {"username": username, "salt": salt.hex(), "password_hash": digest.hex(), "iterations": 600_000}
with os.fdopen(os.open(config, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
    json.dump(data, f)
print("Admin password configured. No plaintext password was stored.")
