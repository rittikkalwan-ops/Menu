"""Optional: generate ADMIN_PASSWORD_HASH so the plain password never sits in your host's settings."""
import getpass
from werkzeug.security import generate_password_hash
p = getpass.getpass("New owner password (min 10 chars): ")
assert len(p) >= 10, "too short"
print("\nADMIN_PASSWORD_HASH=" + generate_password_hash(p))
