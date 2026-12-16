"""Check that this computer can connect to the project database."""

import os
import sys
from pathlib import Path

try:
    import psycopg
    from dotenv import load_dotenv
except ImportError:
    sys.exit(
        "Faltan dos piezas. Ejecuta esto y vuelve a probar:\n"
        'python -m pip install "psycopg[binary]" python-dotenv'
    )

# Read .env from the folder of this script, wherever the command is run from
env_file = Path(__file__).resolve().parent / ".env"
if not env_file.exists():
    sys.exit(f"No encuentro el fichero .env. Debe estar aqui: {env_file}")

# utf-8-sig also accepts files saved with a byte order mark
load_dotenv(env_file, override=True, encoding="utf-8-sig")
url = os.environ.get("DATABASE_URL", "").strip()

if not url:
    sys.exit("La linea DATABASE_URL= del fichero .env esta vacia.")
if "[YOUR-PASSWORD]" in url or "[PASSWORD]" in url:
    sys.exit("Falta cambiar [YOUR-PASSWORD] por la contrasena de la base de datos.")

try:
    with psycopg.connect(url, connect_timeout=15) as conn:
        version = conn.execute("select extensions.postgis_version()").fetchone()[0]
except psycopg.Error as error:
    sys.exit(f"No se ha podido conectar o consultar:\n{error}")

print(f"Conexion correcta. PostGIS {version}")
