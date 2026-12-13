"""Dependencias de FastAPI: conexión a BD y usuarios autenticados."""

import sqlite3
from fastapi import Depends, HTTPException, Header

from src import config
from src.api import security


def get_db():
    if not config.DB_PATH.exists():
        raise HTTPException(500, "Base de datos no inicializada")

    con = sqlite3.connect(
        config.DB_PATH,
        check_same_thread=False,
        timeout=10,
    )
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")

    try:
        yield con
    finally:
        con.close()


def _bearer(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Token faltante")
    return authorization[7:].strip()


def _decode(authorization: str | None) -> dict:
    try:
        return security.decode_token(_bearer(authorization))
    except Exception:
        raise HTTPException(401, "Token inválido o expirado")


def get_current_participant(authorization: str | None = Header(None)) -> dict:
    payload = _decode(authorization)
    if payload.get("scope") != "participant":
        raise HTTPException(403, "Se requiere token de participante")
    return {"usuario": payload["sub"]}


def get_current_admin(authorization: str | None = Header(None)) -> dict:
    payload = _decode(authorization)
    if payload.get("scope") != "admin":
        raise HTTPException(403, "Se requiere token de administrador")
    return {"scope": "admin"}