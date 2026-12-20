"""API contract: no endpoint may disappear or lose a method by accident.

Shipped iOS and Android builds keep calling old endpoints for months, so removing or renaming
a route breaks real users even if the web app is updated. tests/route_contract.txt is the
committed list of "METHOD /path" lines.

  * A route missing from the app -> FAIL (a breaking change; needs Adam's explicit decision).
  * A new route -> passes, with a reminder to refresh the contract:
        python scripts/gen_backend_map.py
"""
import os

CONTRACT = os.path.join(os.path.dirname(__file__), "route_contract.txt")


def current_routes(app):
    out = set()
    for rule in app.url_map.iter_rules():
        if rule.endpoint == "static":
            continue
        for m in sorted(rule.methods - {"HEAD", "OPTIONS"}):
            out.add(f"{m} {rule.rule}")
    return out


def test_no_route_removed(app):
    with open(CONTRACT, encoding="utf-8") as f:
        expected = {line.strip() for line in f if line.strip() and not line.startswith("#")}
    actual = current_routes(app)
    missing = sorted(expected - actual)
    assert not missing, (
        "These API routes exist in the committed contract but not in the app. Shipped iOS/Android "
        "builds may still call them:\n  " + "\n  ".join(missing) +
        "\nIf the removal is intentional and approved, regenerate: python scripts/gen_backend_map.py"
    )
    added = sorted(actual - expected)
    if added:
        print("\nNew routes not yet in route_contract.txt (run scripts/gen_backend_map.py):\n  " + "\n  ".join(added))
