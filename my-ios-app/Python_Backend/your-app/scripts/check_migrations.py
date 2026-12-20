"""Static safety checks for Alembic migrations. Needs no database.

    python scripts/check_migrations.py                         # compare against origin/Adam_July2025
    python scripts/check_migrations.py --base <git-ref>        # e.g. in CI

Errors (exit 1):
  * history is not one straight line (more than one root or head, or a fork),
  * a migration that already exists on the base branch was modified, renamed or deleted
    (it may already be applied on staging/prod; write a new migration instead),
  * a NEW migration:
      - adds a NOT NULL column without server_default (fails on tables that have rows),
      - makes an existing column NOT NULL without a server_default or backfill,
      - drops a table/column/index/constraint, changes a column type, renames, or runs raw
        DELETE/UPDATE/DROP/TRUNCATE/ALTER SQL, unless the file says why with a line
        `# destructive-ok: <reason>` (that reason then goes to Adam before prod),
      - has an empty downgrade().
"""
import argparse
import ast
import os
import re
import subprocess
import sys

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSIONS = os.path.join(APP_ROOT, "migrations", "versions")

DESTRUCTIVE_OPS = {
    "drop_table", "drop_column", "drop_index", "drop_constraint", "rename_table",
    "drop_table_comment", "drop_column_comment",
}
RAW_SQL_DANGER = re.compile(r"\b(DELETE\s+FROM|UPDATE\s+\w+\s+SET|DROP\s+|TRUNCATE|ALTER\s+TABLE)", re.I)


def git(*args):
    r = subprocess.run(["git", *args], cwd=APP_ROOT, capture_output=True, text=True)
    return r.returncode, r.stdout.strip()


def load_revisions():
    revs = {}
    for f in sorted(os.listdir(VERSIONS)):
        if not f.endswith(".py"):
            continue
        txt = open(os.path.join(VERSIONS, f), encoding="utf-8").read()
        r = re.search(r"^revision\s*=\s*['\"]([^'\"]+)", txt, re.M)
        d = re.search(r"^down_revision\s*=\s*(.+)$", txt, re.M)
        if not r:
            continue
        down = d.group(1).strip() if d else "None"
        down = None if down == "None" else re.findall(r"['\"]([^'\"]+)['\"]", down)
        revs[r.group(1)] = (down, f, txt)
    return revs


def check_graph(revs, errors):
    roots = [r for r, (d, _, _) in revs.items() if not d]
    if len(roots) != 1:
        errors.append(f"Expected exactly one base migration, found {roots}")
    parents = {}
    for r, (d, f, _) in revs.items():
        for p in d or []:
            if p not in revs:
                errors.append(f"{f}: down_revision {p} does not exist")
            parents.setdefault(p, []).append(r)
    forks = {p: c for p, c in parents.items() if len(c) > 1}
    for p, c in forks.items():
        errors.append(f"History forks at {p}: {c}. Re-parent the newer one onto the latest head.")
    heads = [r for r in revs if r not in parents]
    if len(heads) != 1:
        errors.append(f"Expected exactly one head, found {heads}")
    return heads[0] if len(heads) == 1 else None


def changed_vs_base(base):
    rc, _ = git("rev-parse", "--verify", "--quiet", base)
    if rc != 0:
        return None
    rel = os.path.relpath(VERSIONS, APP_ROOT).replace("\\", "/")
    # --relative: paths come back relative to APP_ROOT (git's cwd here), like ls-files below.
    rc, out = git("diff", "--relative", "--name-status", "-M", base, "--", rel)
    # include uncommitted and untracked files too
    _, untracked = git("ls-files", "--others", "--exclude-standard", "--", rel)
    rows = [line.split("\t") for line in out.splitlines() if line.strip()]
    rows += [["A", p] for p in untracked.splitlines() if p.strip()]
    return rows


def _kw(call, name):
    for k in call.keywords:
        if k.arg == name:
            return k.value
    return None


def _is_false(node):
    return isinstance(node, ast.Constant) and node.value is False


def lint_new_file(path, errors, warnings):
    txt = open(path, encoding="utf-8").read()
    name = os.path.basename(path)
    destructive_ok = re.search(r"#\s*destructive-ok:\s*\S", txt)
    tree = ast.parse(txt)
    funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}

    up = funcs.get("upgrade")
    down = funcs.get("downgrade")
    if down is None or all(isinstance(s, (ast.Pass, ast.Expr)) for s in down.body):
        errors.append(f"{name}: downgrade() is empty. Every migration needs a working rollback.")

    for node in ast.walk(up or tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        op = node.func.attr
        line = node.lineno
        if op == "add_column":
            for arg in node.args:
                if isinstance(arg, ast.Call) and getattr(arg.func, "attr", "") == "Column":
                    if _is_false(_kw(arg, "nullable")) and _kw(arg, "server_default") is None:
                        errors.append(f"{name}:{line}: add_column NOT NULL without server_default. Fails on tables with existing rows.")
        elif op == "alter_column":
            if _is_false(_kw(node, "nullable")) and _kw(node, "server_default") is None:
                warnings.append(f"{name}:{line}: alter_column sets NOT NULL. Make sure existing NULLs are backfilled first (UPDATE ... before this line).")
            if _kw(node, "type_") is not None and not destructive_ok:
                errors.append(f"{name}:{line}: alter_column changes a column type. Risky on live data; add '# destructive-ok: <reason>' if intended.")
            if _kw(node, "new_column_name") is not None and not destructive_ok:
                errors.append(f"{name}:{line}: renames a column. Breaks running code and shipped apps; add '# destructive-ok: <reason>' if intended.")
        elif op in DESTRUCTIVE_OPS and not destructive_ok:
            errors.append(f"{name}:{line}: {op} in upgrade(). Destructive on prod data; add '# destructive-ok: <reason>' if intended (Adam takes a backup first).")
        elif op == "execute":
            sql = ast.get_source_segment(txt, node) or ""
            if RAW_SQL_DANGER.search(sql) and not destructive_ok:
                errors.append(f"{name}:{line}: raw SQL that modifies or drops data. Add '# destructive-ok: <reason>' if intended.")
    if destructive_ok:
        warnings.append(f"{name}: marked destructive-ok ({destructive_ok.group(0).strip()}). Adam must take a DB backup before running it on prod.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="origin/Adam_July2025")
    args = ap.parse_args()

    errors, warnings = [], []
    revs = load_revisions()
    head = check_graph(revs, errors)

    rows = changed_vs_base(args.base)
    new_files = []
    if rows is None:
        warnings.append(f"Base ref {args.base} not found; skipped the 'existing migrations unchanged' check.")
    else:
        for row in rows:
            status, paths = row[0], row[1:]
            if status.startswith("A"):
                new_files.append(paths[-1])
            elif status.startswith(("M", "D", "R")):
                errors.append(
                    f"Existing migration changed ({status}): {' -> '.join(paths)}. It may already be applied on "
                    "staging/prod. Restore it and write a NEW migration instead."
                )
    for p in new_files:
        full = os.path.normpath(os.path.join(APP_ROOT, p))
        if os.path.exists(full) and full.endswith(".py"):
            lint_new_file(full, errors, warnings)

    print(f"Migrations: {len(revs)} files, head = {head}")
    if new_files:
        print("New since base: " + ", ".join(os.path.basename(p) for p in new_files))
    for w in warnings:
        print(f"WARNING: {w}")
    for e in errors:
        print(f"ERROR: {e}")
    if errors:
        sys.exit(1)
    print("Migration static checks passed.")


if __name__ == "__main__":
    main()
