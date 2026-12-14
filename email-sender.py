"""Envía credenciales y marca email_sent_at en PostgreSQL."""

import sys
import argparse
import pandas as pd

from src import config, mailer, loader, db


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--to")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--no-mark", action="store_true")
    args = parser.parse_args()

    smtp = config.get_smtp_config()
    if not smtp["enabled"] and not args.dry_run:
        print("❌ EMAIL_ENABLED=false. Actívalo o usa --dry-run.")
        return 1

    if not config.CSV_PARTICIPANTES.exists():
        print(f"❌ No existe {config.CSV_PARTICIPANTES}. Corre data-processing.py primero.")
        return 1

    df = pd.read_csv(config.CSV_PARTICIPANTES, dtype=str).fillna("")

    if args.to:
        df = df[df["email"].str.strip() == args.to]
        if df.empty:
            print(f"❌ No se encontró el correo {args.to}.")
            return 1

    print(f"📨 Enviando a {len(df)} participante(s) {'(DRY-RUN)' if args.dry_run else ''}...")

    results = mailer.send_all(smtp, df, dry_run=args.dry_run,
                              app_url=config.get_app_url(), limit=args.limit)

    print("\n=== RESULTADOS ===")
    print(results.to_string(index=False))
    print(f"\n📊 OK      : {(results['status'].isin(['sent','dry_run'])).sum()}")
    print(f"📊 Fallidos: {(results['status'] == 'failed').sum()}")
    print(f"📊 Omitidos: {(results['status'] == 'skipped').sum()}")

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