"""Prepare/delete a disposable private workspace for the local Playwright run."""

import json
import sys
from pathlib import Path

from app.db import cfg, engine, session, sql

from .test_structured import embedded

if __name__ == "__main__":
    if not cfg.local_files or cfg.provider != "fake":
        raise SystemExit("Use a disposable local database only")
    if len(sys.argv) == 3 and sys.argv[1] == "cleanup":
        with engine.begin() as c:
            sql(
                c,
                "DELETE FROM organizations WHERE id=:o AND name='Browser private tests'",
                o=sys.argv[2],
            )
    else:
        with engine.begin() as c:
            org = sql(
                c,
                "INSERT INTO organizations(name) VALUES('Browser private tests') RETURNING id",
            ).scalar_one()
            tokens = {}
            for role in ("admin", "approver"):
                sql(
                    c,
                    "INSERT INTO memberships VALUES(:o,:a,:label,:a)",
                    o=org,
                    a=role,
                    label="Test " + role,
                )
                tokens[role] = session(c, org, role)["token"]
            sql(
                c,
                "INSERT INTO suppliers VALUES(:o,'Wadi Paper','SA','300000000000003',NULL)",
                o=org,
            )
            sql(
                c,
                "INSERT INTO purchase_orders VALUES(:o,'PO-82','Wadi Paper','SAR')",
                o=org,
            )
            sql(
                c,
                "INSERT INTO purchase_order_lines VALUES(:o,'PO-82','BX1','Archive boxes',5,600)",
                o=org,
            )
        path = Path(".local") / ("browser-" + str(org) + ".pdf")
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(embedded())
        print(json.dumps({"org": str(org), "file": str(path), **tokens}))
