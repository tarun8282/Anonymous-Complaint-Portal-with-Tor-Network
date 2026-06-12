from databfrom database import SessionLocal
from models import AnonymousUser # Use your actual model name
from security import hash_token
import secrets

db = SessionLocal()
raw_token = secrets.token_hex(32)

admin = AnonymousUser(
    token_hash=hash_token(raw_token), # HASH IT before saving
    is_admin=True
)

db.add(admin)
db.commit()

print("Admin Token (Use this to login):", raw_token)
