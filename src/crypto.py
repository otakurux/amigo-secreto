"""Cifrado simétrico del PIN con Fernet.

Requisitos:
  · PIN_ENCRYPTION_KEY en .env (clave Fernet de 32 bytes en base64).
  · La MISMA clave en local y en producción, o los PINs serán ilegibles.

Seguridad:
  · La BD guarda solo el texto cifrado.
  · Solo quien tenga la clave puede descifrar.
  · Rotar la clave obliga a re-cifrar los PINs existentes.
"""

import os
from cryptography.fernet import Fernet, InvalidToken


def _fernet() -> Fernet:
    k = os.getenv("PIN_ENCRYPTION_KEY", "").strip()
    if not k:
        raise RuntimeError(
            "Falta PIN_ENCRYPTION_KEY en .env.\n"
            "Genera una con: python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
        )
    return Fernet(k.encode())


def encrypt_pin(pin: str) -> str:
    """Cifra un PIN en texto plano. Devuelve un token base64."""
    if pin is None:
        return ""
    return _fernet().encrypt(str(pin).encode("utf-8")).decode("utf-8")


def decrypt_pin(token: str) -> str:
    """Descifra un token. Lanza ValueError si la clave es incorrecta."""
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode("utf-8")).decode("utf-8")
    except InvalidToken as e:
        raise ValueError("No se pudo descifrar el PIN (clave incorrecta o token corrupto)") from e