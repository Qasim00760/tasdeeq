"""Scan unique Git blobs including historical revisions and built assets."""

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path


def git(*args):
    return subprocess.check_output(["git", *args])


def verify():
    findings = []
    seen = set()
    files = 0
    history = git("rev-list", "--all", "--objects").decode().splitlines()
    objects = [x.split(" ", 1) for x in history if " " in x]
    with tempfile.TemporaryDirectory() as root:
        dest = Path(root)

        def check(data, name):
            nonlocal files
            files += 1
            if re.search(
                rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|(?:AIza|sb_secret_)[a-zA-Z0-9_-]{24,}|postgres(?:ql)?(?:\+psycopg)?://[^:/\s]+:[^@\s]+@",
                data,
            ):
                findings.append(name)
            for env in (
                "SUPABASE_SERVICE_ROLE_KEY",
                "GEMINI_API_KEY",
                "FALLBACK_API_KEY",
                "WEBHOOK_SECRET",
                "FILE_SIGNING_SECRET",
                "DATABASE_PASSWORD",
                "DATABASE_URL",
            ):
                value = os.getenv(env, "")
                if (
                    value
                    and len(value) > 10
                    and value.encode() in data
                    and (env != "DATABASE_URL" or name.startswith("dist/"))
                ):
                    findings.append(name)
            # Remove only validated npm integrity fields after scanning raw bytes.
            if name.endswith("package-lock.json"):
                data = re.sub(rb'"integrity": "sha512-[A-Za-z0-9+/]{86}=="', b"", data)
            # Separate adjacent minified statements for the keyword detector.
            # React's password input comparison otherwise captures 100k of JS.
            if name.startswith("dist/") and name.endswith(".js"):
                data = data.replace(b";", b";\n")
            if b"\0" not in data:
                (dest / (str(files) + "_" + Path(name).name)).write_bytes(data)

        for sha, name in objects:
            if sha in seen or git("cat-file", "-t", sha).strip() != b"blob":
                continue
            seen.add(sha)
            if Path(name).name.startswith(".env") and not name.endswith(".example"):
                findings.append(name)
            check(git("cat-file", "blob", sha), name)
        if not Path("dist/index.html").is_file():
            raise SystemExit("Build first")
        for path in Path("dist").rglob("*"):
            if path.is_file():
                check(path.read_bytes(), path.as_posix())
        result = json.loads(
            subprocess.check_output(
                ["detect-secrets", "scan", "--all-files", "--no-verify", "."], cwd=root
            )
        )
        for name, items in result["results"].items():
            for item in items:
                findings.append(f"{name} line {item['line_number']} {item['type']}")
    print(f"Scanned {len(seen)} Git blobs and {files - len(seen)} built files.")
    for hit in findings:
        print(hit)
    if findings:
        raise SystemExit(1)


if __name__ == "__main__":
    verify()
