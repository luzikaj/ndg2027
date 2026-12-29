"""python -m ewidencja – serwer WWW."""
import argparse
import os
import sys

from .server import serve


def main():
    env = os.environ.get
    ap = argparse.ArgumentParser(prog="ewidencja", description="Ewidencja działalności nierejestrowanej")
    ap.add_argument("--host", default=env("EWIDENCJA_HOST", "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(env("EWIDENCJA_PORT", "8080")))
    ap.add_argument("--db", default=env("EWIDENCJA_DB", os.path.expanduser("~/.local/share/ewidencja/ewidencja.db")),
                    help="ścieżka bazy SQLite")
    a = ap.parse_args()
    user, pw = env("EWIDENCJA_USERNAME", "admin"), env("EWIDENCJA_PASSWORD", "")
    local = a.host in ("127.0.0.1", "localhost", "::1")
    if not pw and not local and env("EWIDENCJA_ALLOW_NO_AUTH", "") != "1":
        sys.exit("Ustaw EWIDENCJA_PASSWORD – serwer dostępny z sieci nie wystartuje bez hasła.\n"
                 "(Świadome wyłączenie logowania, np. za własnym proxy: EWIDENCJA_ALLOW_NO_AUTH=1)")
    serve(a.host, a.port, a.db, user, pw)


if __name__ == "__main__":
    main()
