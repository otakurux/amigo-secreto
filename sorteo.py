"""
Ejecuta o reinicia el sorteo en PostgreSQL.

Uso:
  python sorteo.py
  python sorteo.py --info
  python sorteo.py --reset
"""

import sys
import argparse

from src import db, sorteo as sorteo_mod, admin


def _info(con):
    stats = admin.get_stats(con)
    integ = admin.validate_sorteo_integrity(con)
    print(f"\n📊 Participantes        : {stats['total_participantes']}")
    print(f"📊 Asignaciones hechas  : {stats['asignaciones_hechas']}")
    print(f"📊 Sorteo ejecutado     : {'sí' if stats['sorteo_ejecutado'] else 'no'}")
    print(f"🔐 Integridad           : {'OK' if integ['integridad_ok'] else 'FALLA'}")
    for check, ok in integ["checks"].items():
        print(f"     {'✅' if ok else '❌'} {check}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true")
    parser.add_argument("--info", action="store_true")
    args = parser.parse_args()

    con = db.connect()
    try:
        if args.info:
            _info(con)
            return 0
        if args.reset:
            n = sorteo_mod.reset_sorteo(con)
            print(f"🗑️  {n} asignaciones borradas.")
            return 0
        result = sorteo_mod.ejecutar_sorteo(con)
        print(f"\n🎉 Sorteo completado")
        print(f"   Participantes : {result['total']}")
        print(f"   Fecha         : {result['fecha']}")
        print(f"   Semilla       : {result['seed'][:16]}…")
        _info(con)
        return 0
    except ValueError as e:
        print(f"❌ {e}")
        return 1
    finally:
        con.close()


if __name__ == "__main__":
    sys.exit(main())