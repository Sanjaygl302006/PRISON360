"""CLI utilities for PRISON360 administration (e.g. creating the first SUPER_ADMIN)."""

from __future__ import annotations

import argparse
import getpass
import sys

from app.core.database import Base, SessionLocal, engine
from app.core.security import hash_password
from app.db_seed import seed_database
from app.models.entities import Role, User


def create_super_admin(email: str, password: str, full_name: str, facility: str) -> int:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db)
        role = db.query(Role).filter(Role.code == "SUPER_ADMIN").first()
        if not role:
            print("Error: SUPER_ADMIN role not found.", file=sys.stderr)
            return 1

        existing = db.query(User).filter(User.email == email.strip().lower()).first()
        if existing:
            print(f"Error: User with email '{email}' already exists.", file=sys.stderr)
            return 1

        user = User(
            email=email.strip().lower(),
            full_name=full_name.strip(),
            badge_number="SUPER-ADMIN-01",
            facility=facility.strip() or "Karnataka Prisons HQ",
            password_hash=hash_password(password),
            role_id=role.id,
            is_active=True,
        )
        db.add(user)
        db.commit()
        print(f"SUPER_ADMIN created successfully: {user.email} (id={user.id})")
        return 0
    finally:
        db.close()


def init_postgres_db() -> int:
    from urllib.parse import urlparse
    import psycopg
    from app.core.config import get_settings

    settings = get_settings()
    if settings.is_sqlite:
        print("DATABASE_URL is SQLite; no PostgreSQL database creation needed.")
        return 0

    parsed = urlparse(settings.database_url.replace("+psycopg", ""))
    db_name = parsed.path.lstrip("/")
    if not db_name:
        print("Error: No database name found in DATABASE_URL.", file=sys.stderr)
        return 1

    conn = psycopg.connect(
        host=parsed.hostname or "localhost",
        port=parsed.port or 5432,
        user=parsed.username,
        password=parsed.password,
        dbname="postgres",
        autocommit=True,
    )
    try:
        exists = conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (db_name,)
        ).fetchone()
        if exists:
            print(f"Database '{db_name}' already exists.")
        else:
            conn.execute(f'CREATE DATABASE "{db_name}"')
            print(f"Database '{db_name}' created successfully.")
    finally:
        conn.close()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="PRISON360 Admin CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init-db", help="Create the PostgreSQL database configured in DATABASE_URL if missing")

    sa = sub.add_parser("create-super-admin", help="Create the initial SUPER_ADMIN account")
    sa.add_argument("--email", required=True, help="Login email / ID for Super Admin")
    sa.add_argument("--name", default="Super Administrator", help="Full name")
    sa.add_argument("--facility", default="Karnataka Prisons HQ", help="Facility / Range")
    sa.add_argument("--password", default=None, help="Password (min 8 chars; prompted if omitted)")

    args = parser.parse_args()
    if args.command == "init-db":
        return init_postgres_db()
    if args.command == "create-super-admin":
        password = args.password
        if not password:
            password = getpass.getpass("Enter Super Admin password (min 8 chars): ")
        if len(password) < 8:
            print("Error: Password must be at least 8 characters.", file=sys.stderr)
            return 1
        return create_super_admin(args.email, password, args.name, args.facility)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
