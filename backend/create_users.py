"""Create the admin and the test users (all fictitious) if they do not exist yet.

Run from backend/:  python create_users.py
Uses DATABASE_URL from the .env file. Passwords come from SEED_ADMIN_PASSWORD and
SEED_USER_PASSWORD when set; otherwise each new user gets a random one, shown once here
and stored nowhere else. Existing users are never changed.
"""

import os
import secrets
import sys

import psycopg
from dotenv import load_dotenv

from app.data_source import ENV_FILE
from app.passwords import hash_password

# username, first_name, last_name, is_admin, active. SIM-OP09 is inactive to test denied access.
USERS = [
    ("admin", "Administración", "Simulada", True, True),
    ("SIM-OP01", "Operador", "Uno", False, True),
    ("SIM-OP02", "Operadora", "Dos", False, True),
    ("SIM-OP03", "Operador", "Tres", False, True),
    ("SIM-OP09", "Operadora", "Nueve", False, False),
]


def main() -> None:
    load_dotenv(ENV_FILE, encoding="utf-8-sig")
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        sys.exit("Falta DATABASE_URL en el fichero .env.")

    with psycopg.connect(url, prepare_threshold=None, connect_timeout=15) as conn:
        for username, first_name, last_name, is_admin, active in USERS:
            if conn.execute("SELECT 1 FROM users WHERE username = %s", (username,)).fetchone():
                print(f"{username}: ya existe, no se cambia")
                continue
            seed = os.environ.get("SEED_ADMIN_PASSWORD" if is_admin else "SEED_USER_PASSWORD")
            password = seed or secrets.token_urlsafe(12)
            conn.execute(
                "INSERT INTO users (username, password_hash, first_name, last_name, email, is_admin, active)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (username, hash_password(password), first_name, last_name,
                 f"{username.lower()}@example.com", is_admin, active),
            )
            shown = "la indicada" if seed else password
            print(f"{username}: creado ({'admin' if is_admin else 'operador'}"
                  f"{', inactivo' if not active else ''}), contraseña: {shown}")


if __name__ == "__main__":
    main()
