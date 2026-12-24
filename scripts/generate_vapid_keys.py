"""
One-off helper: generates a VAPID keypair for Web Push notifications and
prints the values to paste into .env / Render's Environment tab.
Run once: python scripts/generate_vapid_keys.py
"""
import base64
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid01

v = Vapid01()
v.generate_keys()

public_raw = v.public_key.public_bytes(
    encoding=serialization.Encoding.X962,
    format=serialization.PublicFormat.UncompressedPoint,
)
public_b64url = base64.urlsafe_b64encode(public_raw).decode().rstrip("=")
private_pem = v.private_pem().decode()

print("VAPID_PUBLIC_KEY=" + public_b64url)
print("VAPID_PRIVATE_KEY (PEM, keep this secret) =")
print(private_pem)
print("\nPaste VAPID_PUBLIC_KEY as-is. For VAPID_PRIVATE_KEY, paste the PEM")
print("block with literal \\n between lines if your platform needs a single-line env var.")
