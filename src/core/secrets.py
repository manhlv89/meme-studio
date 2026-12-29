"""Mã hóa OAuth token. Khóa Fernet nằm trong kho bí mật của hệ điều hành (keyring),
không nằm trong DB hay file cấu hình."""
import keyring
from cryptography.fernet import Fernet, InvalidToken

_SERVICE = "meme-studio"
_USER = "token-encryption-key"


def _fernet() -> Fernet:
    key = keyring.get_password(_SERVICE, _USER)
    if not key:
        key = Fernet.generate_key().decode()
        keyring.set_password(_SERVICE, _USER, key)
    return Fernet(key.encode())


def encrypt(plain: str) -> str:
    return _fernet().encrypt(plain.encode()).decode() if plain else ""


def decrypt(token: str) -> str:
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        raise ValueError("Không giải mã được token đã lưu. Hãy ngắt kết nối và kết nối lại tài khoản.")
