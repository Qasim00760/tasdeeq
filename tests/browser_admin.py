"""Short-lived isolated workspace for browser testing, never exposed as an API."""

from app.db import cfg, engine, session, sql

if __name__ == "__main__":
    if not cfg.local_files or cfg.provider != "fake":
        raise SystemExit("Use a disposable local database")
    with engine.begin() as c:
        org = sql(
            c,
            "INSERT INTO organizations(name,expires_at) VALUES('Browser tests',now()+interval '1 hour') RETURNING id",
        ).scalar_one()
        sql(
            c, "INSERT INTO memberships VALUES(:o,'tester','Test admin','admin')", o=org
        )
        print(session(c, org, "tester")["token"])
