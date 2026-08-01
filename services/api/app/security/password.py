from passlib.context import CryptContext
import re

password_context = CryptContext(schemes=["argon2"], deprecated="auto")

def hash_password(password: str) -> str:
    return password_context.hash(password)

def verify_password(password: str, password_hash: str) -> bool:
    return password_context.verify(password, password_hash)

def validate_password_strength(password: str) -> None:
    checks = [len(password) >= 12, bool(re.search(r"[A-Z]", password)), bool(re.search(r"[a-z]", password)), bool(re.search(r"\d", password)), bool(re.search(r"[^A-Za-z0-9]", password))]
    if not all(checks):
        raise ValueError("Password must be at least 12 characters and include uppercase, lowercase, number and special character")
