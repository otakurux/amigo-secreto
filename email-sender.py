"""
Envía credenciales del CSV a los correos del formulario y marca `email_sent_at`
en la BD para los envíos exitosos.

Uso:
  python email-sender.py --dry-run
  python email-sender.py --to tu_correo@gmail.com
  python email-sender.py
"""

import sys
import sqlite3
import argparse
import pandas as pd

from src import config, mailer, loader


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true",
                        help="No envía; muestra qué haría")
    parser.add_argument("--to", help="Enviar solo a este correo")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--no-mark", action="store_true",
                        help="No actualizar email_sent_at en la BD")
    args = parser.parse_args()

    smtp = config.get_smtp_config()
    if not smtp["enabled"] and not args.dry_run:
        print("❌ EMAIL_ENABLED=false en .env. Actívalo o usa --dry-run.")
        return 1

    if not config.CSV_PARTICIPANTES.exists():
        print(f"❌ No existe {config.CSV_PARTICIPANTES}. Corre data-processing.py primero.")
        return 1

    df = pd.read_csv(config.CSV_PARTICIPANTES, dtype=str).fillna("")

    if args.to:
        df = df[df["email"].str.strip() == args.to]
        if df.empty:
            print(f"❌ No se encontró el correo {args.to} en el CSV.")
            return 1

    print(f"📨 Enviando a {len(df)} participante(s) "
          f"{'(DRY-RUN)' if args.dry_run else ''}...")

    results = mailer.send_all(
        smtp, df, dry_run=args.dry_run,
        app_url=config.get_app_url(), limit=args.limit,
    )

    print("\n=== RESULTADOS ===")
    print(results.to_string(index=False))
    print(f"\n📊 OK      : {(results['status'].isin(['sent','dry_run'])).sum()}")
    print(f"📊 Fallidos: {(results['status'] == 'failed').sum()}")
    print(f"📊 Omitidos: {(results['status'] == 'skipped').sum()}")

    # Marcar email_sent_at solo para envíos reales exitosos
    if not args.dry_run and not args.no_mark:
        enviados = results.loc[results["status"] == "sent", "usuario"].tolist()
        if enviados and config.DB_PATH.exists():
            con = sqlite3.connect(config.DB_PATH)
            try:
                n = loader.mark_email_sent(con, enviados)
                print(f"\n🗄️  BD actualizada: {n} fila(s) con email_sent_at")
            finally:
                con.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())