"""check_db.py — Diagnóstico rápido de la base de datos."""

from src import db

def main():
    try:
        con = db.connect()
        with con.cursor() as cur:
            print("🔍 Verificando estado de la base de datos...")

            # 1. Total de participantes
            cur.execute("SELECT COUNT(*) FROM participantes")
            total = cur.fetchone()[0]
            print(f"Total participantes: {total}")

            if total == 0:
                print("⚠️  La tabla 'participantes' está VACÍA. Ejecuta `python data-load.py --recreate`.")
                return

            # 2. Participantes sin asignar
            cur.execute("SELECT COUNT(*) FROM participantes WHERE asignado_a IS NULL")
            sin_asignar = cur.fetchone()[0]
            print(f"Participantes sin asignar (asignado_a IS NULL): {sin_asignar}")

            # 3. Participantes con asignación
            cur.execute("SELECT COUNT(*) FROM participantes WHERE asignado_a IS NOT NULL")
            asignados = cur.fetchone()[0]
            print(f"Participantes con asignación: {asignados}")

            # 4. Mostrar algunos ejemplos
            cur.execute("SELECT usuario, asignado_a FROM participantes LIMIT 5")
            print("\nMuestra de asignaciones (usuario -> asignado_a):")
            for u, a in cur.fetchall():
                print(f"  {u} -> {a}")

        con.close()
    except Exception as e:
        print(f"❌ Error al conectar: {e}")

if __name__ == "__main__":
    main()