"""Provision initial membership for a confirmed Supabase Auth user."""

import argparse
from uuid import UUID

from app.db import engine, sql


def provision(name, actor):
    with engine.begin() as c:
        if not sql(
            c,
            "SELECT 1 FROM auth.users WHERE id=:id AND email_confirmed_at IS NOT NULL",
            id=actor,
        ).scalar():
            raise SystemExit("Confirm the admin in Supabase Auth first.")
        org = sql(
            c, "INSERT INTO organizations(name) VALUES(:name) RETURNING id", name=name
        ).scalar_one()
        sql(
            c,
            "INSERT INTO memberships VALUES(:o,:actor,'Administrator','admin')",
            o=org,
            actor=str(actor),
        )
        print("Organization created", org)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("name")
    parser.add_argument("admin", type=UUID)
    args = parser.parse_args()
    provision(args.name, args.admin)
