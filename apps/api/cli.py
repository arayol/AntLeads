"""Administrative CLI helpers (bootstrap admin without static passwords)."""

import argparse
import asyncio
import getpass
import json
import sys

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.database import AsyncSessionLocal, init_db
from apps.api.models import UserORM
from apps.api.security import hash_password

MIN_PASSWORD_LENGTH = 8


async def create_admin(session: AsyncSession, username: str, password: str) -> UserORM:
    """Create an admin user that must change the password on first login."""
    normalized = username.strip().lower()
    if not normalized:
        raise ValueError("username is required")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"password must be at least {MIN_PASSWORD_LENGTH} characters")
    existing = await session.execute(
        select(UserORM).where(func.lower(UserORM.username) == normalized)
    )
    if existing.scalar_one_or_none() is not None:
        raise ValueError(f"user already exists: {normalized}")
    user = UserORM(
        username=normalized,
        password_hash=hash_password(password),
        is_admin=True,
        is_active=True,
        must_change_password=True,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


def _prompt_password() -> str:
    first = getpass.getpass("Password: ")
    second = getpass.getpass("Confirm password: ")
    if first != second:
        raise ValueError("passwords do not match")
    return first


async def _run_create_admin(username: str) -> None:
    await init_db()
    async with AsyncSessionLocal() as session:
        password = _prompt_password()
        user = await create_admin(session, username, password)
        print(f"Admin user created: {user.username}. Password change is required on first login.")


async def _run_migrate_companies(apply: bool) -> None:
    from apps.api.database import engine
    from apps.api.services.companies import ensure_company_schema, run_company_migration

    if apply:
        await ensure_company_schema(engine)
    async with AsyncSessionLocal() as session:
        report = await run_company_migration(session, apply=apply)
    print(json.dumps(report, indent=2, ensure_ascii=False))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="antleads-admin")
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser(
        "create-admin", help="create an admin user with an interactive password prompt"
    )
    create.add_argument("--username", required=True)
    migrate = sub.add_parser(
        "migrate-companies",
        help="group leads into companies (use --dry-run first; --apply writes to the database)",
    )
    mode = migrate.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "create-admin":
        try:
            asyncio.run(_run_create_admin(args.username))
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
    elif args.command == "migrate-companies":
        try:
            asyncio.run(_run_migrate_companies(apply=bool(args.apply)))
        except (ValueError, RuntimeError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
