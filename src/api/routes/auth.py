"""src/api/routes/auth.py"""

import hmac
import hashlib
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from src import config
from src.api import security
from src.api.deps import get_db

router = APIRouter(prefix="/api/auth", tags=["auth"])


class ParticipantLogin(BaseModel):
    usuario: str
    codigo: str
    pin: str


class AdminLogin(BaseModel):
    token: str


@router.post("/participant/login")
def participant_login(body: ParticipantLogin, con=Depends(get_db)):
    with con.cursor() as cur:
        cur.execute(
            "SELECT nombre, pin_hash FROM participantes "
            "WHERE usuario=%s AND codigo=%s",
            (body.usuario.strip(), body.codigo.strip()),
        )
        row = cur.fetchone()

    if not row:
        raise HTTPException(401, "Usuario o código incorrectos")
    if hashlib.sha256(body.pin.encode()).hexdigest() != row[1]:
        raise HTTPException(401, "PIN incorrecto")

    return {
        "token": security.create_participant_token(body.usuario.strip()),
        "usuario": body.usuario.strip(),
        "nombre": row[0],
    }


@router.post("/admin/login")
def admin_login(body: AdminLogin):
    expected = config.get_admin_token()
    if not expected or not hmac.compare_digest(
        body.token.strip().encode("utf-8"),
        expected.encode("utf-8"),
    ):
        raise HTTPException(401, "Token de administrador inválido")
    return {"token": security.create_admin_token()}