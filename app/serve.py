"""Run the API and one supervised worker on a single web instance."""

import os
import signal
import subprocess
import sys
import time


def main():
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    api = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "0.0.0.0",
            "--port",
            os.environ.get("PORT", "8000"),
            "--no-access-log",
        ]
    )
    worker = subprocess.Popen([sys.executable, "-m", "app.worker"])

    def stop(*_):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    try:
        while worker.poll() is None and api.poll() is None:
            time.sleep(1)
        raise SystemExit(1)
    finally:
        for proc in (worker, api):
            if proc.poll() is None:
                proc.terminate()
        for proc in (worker, api):
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    main()
