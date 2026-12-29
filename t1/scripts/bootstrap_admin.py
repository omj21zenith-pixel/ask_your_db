"""Make an existing, confirmed Supabase Auth user an active admin in the All Regions group.

    python scripts/bootstrap_admin.py --email you@example.com

Needs DB_URL_MIGRATIONS in the environment. Run scripts/seed.py first.
"""

import argparse
import os
import sys

import psycopg


class BootstrapError(Exception):
    pass


def bootstrap_admin(conn: psycopg.Connection, email: str) -> None:
    with conn.transaction():
        user = conn.execute(
            "select id, email, email_confirmed_at from auth.users"
            " where lower(email) = lower(%s) and deleted_at is null",
            (email.strip(),),
        ).fetchone()
        if user is None:
            raise BootstrapError("No Auth user has that email. Add them in Supabase first.")
        user_id, stored_email, confirmed_at = user
        if confirmed_at is None:
            raise BootstrapError("That user's email is not confirmed. Confirm it in Supabase.")
        group = conn.execute("select id from app.groups where name = 'All Regions'").fetchone()
        if group is None:
            raise BootstrapError("The All Regions group is missing. Run scripts/seed.py first.")

        conn.execute(
            "insert into app.profiles (id, email, display_name, role, status)"
            " values (%s, %s, %s, 'admin', 'active')"
            " on conflict (id) do update set role = 'admin', status = 'active'",
            (user_id, stored_email, stored_email.split("@")[0]),
        )
        conn.execute(
            "insert into app.user_groups (user_id, group_id) values (%s, %s)"
            " on conflict do nothing",
            (user_id, group[0]),
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Promote an existing Auth user to admin.")
    parser.add_argument("--email", required=True)
    args = parser.parse_args()
    url = os.environ.get("DB_URL_MIGRATIONS")
    if not url:
        print("Set DB_URL_MIGRATIONS in this terminal first.", file=sys.stderr)
        return 1
    try:
        with psycopg.connect(url) as conn:
            bootstrap_admin(conn, args.email)
    except BootstrapError as exc:
        print(exc, file=sys.stderr)
        return 1
    print("Done: the user is an active admin in All Regions.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
