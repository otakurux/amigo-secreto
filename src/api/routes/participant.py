"""src/api/routes/participant.py"""

from fastapi import APIRouter, Depends, HTTPException

from src.api.deps import get_db, get_current_participant

router = APIRouter(prefix="/api/me", tags=["participant"])


@router.get("/assignment")
def my_assignment(
    con=Depends(get_db),
    current=Depends(get_current_participant),
):
    usuario = current["usuario"]

    with con.cursor() as cur:
        cur.execute("SELECT asignado_a FROM participantes WHERE usuario=%s", (usuario,))
        row = cur.fetchone()

        if not row:
            raise HTTPException(404, "Participante no encontrado")
        if not row[0]:
            raise HTTPException(409, "El sorteo aún no se ha ejecutado")

        cur.execute(
            "SELECT nombre, steam_usuario, steam_perfil, steam_wishlist, "
            "       generos, no_recibir "
            "FROM participantes WHERE usuario=%s",
            (row[0],),
        )
        amigo = cur.fetchone()

    if not amigo:
        raise HTTPException(500, "Datos del amigo secreto inconsistentes")

    return {
        "amigo_secreto": {
            "nombre":         amigo[0],
            "steam_usuario":  amigo[1],
            "steam_perfil":   amigo[2],
            "steam_wishlist": amigo[3],
            "generos":        amigo[4],
            "no_recibir":     amigo[5],
        }
    }