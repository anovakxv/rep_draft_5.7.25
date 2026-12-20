"""One-command backend gate. Run before any backend change leaves this machine.

    cd my-ios-app/Python_Backend/your-app
    python scripts/backend_check.py              # static checks + full tests on a throwaway Postgres
    python scripts/backend_check.py --base REF   # compare migrations against REF (default origin/Adam_July2025)

Steps:
  1. Migration static checks (scripts/check_migrations.py)
  2. Backend map + route contract are current (scripts/gen_backend_map.py --check)
  3. pytest, on Postgres. If TEST_DATABASE_URL isn't set, this starts a THROWAWAY local
     Postgres cluster in a temp folder (needs PostgreSQL's initdb/pg_ctl installed), uses it,
     and deletes it afterwards. It never connects to Render.

Exit code 0 = everything passed. Same checks run in GitHub Actions (backend-ci.yml).
"""
import argparse
import glob
import os
import shutil
import socket
import subprocess
import sys
import tempfile

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable


def run(label, cmd, env=None):
    print(f"\n=== {label}\n$ {' '.join(cmd)}", flush=True)
    r = subprocess.run(cmd, cwd=APP_ROOT, env=env)
    ok = r.returncode == 0
    print(f"--- {label}: {'PASS' if ok else 'FAIL'}", flush=True)
    return ok


def find_pg_bin():
    exe = ".exe" if os.name == "nt" else ""
    p = shutil.which("pg_ctl")
    if p:
        return os.path.dirname(p)
    for pattern in (r"C:\Program Files\PostgreSQL\*\bin", "/usr/lib/postgresql/*/bin", "/opt/homebrew/opt/postgresql*/bin", "/usr/local/opt/postgresql*/bin"):
        for d in sorted(glob.glob(pattern), reverse=True):
            if os.path.exists(os.path.join(d, "pg_ctl" + exe)):
                return d
    return None


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class ThrowawayPostgres:
    def __init__(self, bindir):
        self.bindir = bindir
        self.dir = tempfile.mkdtemp(prefix="rep_pg_")
        self.data = os.path.join(self.dir, "data")
        self.port = free_port()

    def _bin(self, name):
        return os.path.join(self.bindir, name + (".exe" if os.name == "nt" else ""))

    def __enter__(self):
        subprocess.run([self._bin("initdb"), "-D", self.data, "-U", "postgres", "-A", "trust", "-E", "UTF8"],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run([self._bin("pg_ctl"), "-D", self.data, "-o", f"-p {self.port} -h 127.0.0.1",
                        "-l", os.path.join(self.dir, "pg.log"), "-w", "start"],
                       check=True, stdout=subprocess.DEVNULL)
        return f"postgresql://postgres@127.0.0.1:{self.port}/postgres"

    def __exit__(self, *exc):
        subprocess.run([self._bin("pg_ctl"), "-D", self.data, "-m", "fast", "-w", "stop"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        shutil.rmtree(self.dir, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="origin/Adam_July2025")
    args, pytest_args = ap.parse_known_args()

    results = []
    results.append(run("Migration static checks", [PY, "scripts/check_migrations.py", "--base", args.base]))
    results.append(run("Backend map + route contract current", [PY, "scripts/gen_backend_map.py", "--check"]))

    env = dict(os.environ)
    pytest_cmd = [PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests", *pytest_args]
    if env.get("TEST_DATABASE_URL"):
        results.append(run("Tests (Postgres from TEST_DATABASE_URL)", pytest_cmd, env))
    else:
        bindir = find_pg_bin()
        if not bindir:
            print("\nWARNING: no TEST_DATABASE_URL and no local PostgreSQL found. Postgres tests will be SKIPPED "
                  "(CI still runs them). Install PostgreSQL or set TEST_DATABASE_URL to run them here.")
            results.append(run("Tests (no Postgres: contract + boot only)", pytest_cmd, env))
        else:
            with ThrowawayPostgres(bindir) as url:
                env["TEST_DATABASE_URL"] = url
                results.append(run(f"Tests (throwaway Postgres on {url.rsplit('@', 1)[1]})", pytest_cmd, env))

    print("\n" + ("BACKEND GATE: PASS" if all(results) else "BACKEND GATE: FAIL"))
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
