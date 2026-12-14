"""src/crypto.py — Cifrado simétrico del PIN con Fernet."""

import os
from cryptography.fernet import Fernet, InvalidToken


def _fernet() -> Fernet:
    k = os.getenv("PIN_ENCRYPTION_KEY", "").strip()
    if not k:
        raise RuntimeError(
            "Falta PIN_ENCRYPTION_KEY en .env.\n"
            "Genera una con: python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
        )
    if len(k) != 44:
        raise ValueError(f"PIN_ENCRYPTION_KEY inválida: longitud {len(k)} (se esperaban 44).")
    return Fernet(k.encode())


def encrypt_pin(pin: str) -> str:
    if pin is None:
        return ""
    return _fernet().encrypt(str(pin).encode("utf-8")).decode("utf-8")


def decrypt_pin(token: str) -> str:
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode("utf-8")).decode("utf-8")
    except InvalidToken as e:
        raise ValueError("No se pudo descifrar el PIN (clave incorrecta o token corrupto)") from e