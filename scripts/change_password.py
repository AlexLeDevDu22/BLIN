"""Change the password of a wallet's coldkey, on this computer. Nothing is sent anywhere.

    uv run python scripts/change_password.py blin-owner
"""
import os
import sys
from getpass import getpass

import bittensor as bt

wallet = bt.Wallet(name=sys.argv[1])
path = wallet.coldkey_file.path
key = wallet.get_coldkey(getpass("Current password: "))
new = getpass("New password (12 characters or more): ")
if len(new) < 12 or new != getpass("Same new password again: "):
    sys.exit("Too short, or the two do not match. Nothing changed.")
# Written beside the old file, read back, and only then put in its place.
fresh = type(wallet.coldkey_file)(f"{path}.new")
try:
    fresh.set_keypair(key, encrypt=True, overwrite=True, password=new)
    assert fresh.is_encrypted() and fresh.get_keypair(new).ss58_address == wallet.coldkeypub.ss58_address
    os.replace(fresh.path, path)
finally:
    if os.path.exists(fresh.path):
        os.remove(fresh.path)
print(f"Password changed for {wallet.coldkeypub.ss58_address}")
