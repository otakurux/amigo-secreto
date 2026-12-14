"""
Envía credenciales leyendo los PINs descifrados desde PostgreSQL.

Uso:
  python email-sender.py --dry-run
  python email-sender.py --to tu_correo@gmail.com
  python email-sender.py
  python email-sender.py --all          # reenvía a todos (ignora email_sent_at)
"""

import sys
import argparse
import pandas as pd

from src import config, mailer, loader, db
from src.crypto import decrypt_pin


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--to", help="Enviar solo a este correo")
    parser.add_argument("--all", action="store_true",
                        help="Enviar a todos (incluye los ya enviados)")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--no-mark", action="store_true")
    args = parser.parse_args()

    smtp = config.get_smtp_config()
    if not smtp["enabled"] and not args.dry_run:
        print("❌ EMAIL_ENABLED=false. Actívalo o usa --dry-run.")
        return 1

    # 1. Leer de la BD
    con = db.connect()
    try:
        with con.cursor() as cur:
            if args.all:
                cur.execute("""
                    SELECT usuario, nombre, email, codigo, pin_encrypted
                    FROM participantes ORDER BY usuario
                """)
            else:
                cur.execute("""
                    SELECT usuario, nombre, email, codigo, pin_encrypted
                    FROM participantes
                    WHERE email_sent_at IS NULL
                    ORDER BY usuario
                """)
            rows = cur.fetchall()
    finally:
        con.close()

    if not rows:
        print("ℹ️  Nada que enviar (todos tienen email_sent_at).")
        return 0

    # 2. Construir df con PIN descifrado
    data: list[dict] = []
    skipped = 0
    for usuario, nombre, email, codigo, pin_enc in rows:
        if not pin_enc:
            print(f"⚠️  {usuario}: PIN no disponible en BD")
            skipped += 1
            continue
        try:
            pin = decrypt_pin(pin_enc)
        except Exception as e:
            print(f"⚠️  {usuario}: no se pudo descifrar el PIN ({e})")
            skipped += 1
            continue
        data.append({
            "usuario": usuario, "nombre": nombre,
            "email": email, "codigo": codigo, "pin": pin,
        })

    if not data:
        print(f"❌ No hay filas válidas para enviar. Omitidos: {skipped}")
        return 1

    df = pd.DataFrame(data)

    if args.to:
        df = df[df["email"].str.strip() == args.to]
        if df.empty:
            print(f"❌ No se encontró el correo {args.to} en la BD.")
            return 1

    print(f"📨 Enviando a {len(df)} participante(s) {'(DRY-RUN)' if args.dry_run else ''}...")

    results = mailer.send_all(smtp, df, dry_run=args.dry_run,
                              app_url=config.get_app_url(), limit=args.limit)

    print("\n=== RESULTADOS ===")
    print(results.to_string(index=False))
    print(f"\n📊 OK      : {(results['status'].isin(['sent','dry_run'])).sum()}")
    print(f"📊 Fallidos: {(results['status'] == 'failed').sum()}")
    print(f"📊 Omitidos: {(results['status'] == 'skipped').sum() + skipped}")

    if not args.dry_run and not args.no_mark:
        enviados = results.loc[results["status"] == "sent", "usuario"].tolist()
        if enviados:
            con = db.connect()
            try:
                n = loader.mark_email_sent(con, enviados)
                print(f"\n🗄️  BD actualizada: {n} fila(s) con email_sent_at")
            finally:
                con.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())