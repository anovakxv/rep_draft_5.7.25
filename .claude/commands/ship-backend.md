---
description: Take the current backend (and optional web) change through the gate, review, staging and production, with Adam approving each deploy and running each migration.
---

Ship the current backend change for Rep. Follow `my-ios-app/Python_Backend/your-app/BACKEND_GUIDE.md`. Adam approves every push and runs every Render migration himself.

1. **Scope.** `git status` and `git diff --stat`. Classify the change: L1 code-only, L2 additive migration, L3 destructive/breaking (guide §5). If L3 and Adam hasn't explicitly decided it, stop and ask. Note any web-app/iOS/Android parts.
2. **Generated files.** If routes, tables or migrations changed: `cd my-ios-app/Python_Backend/your-app && venv/Scripts/python.exe scripts/gen_backend_map.py`.
3. **Gate.** `venv/Scripts/python.exe scripts/backend_check.py`. Must end with `BACKEND GATE: PASS`. Fix and rerun on failure. If there are web changes, run the web gate too (`web-tester` steps 1 and 2).
4. **Review (in parallel).** `backend-reviewer` on the diff; `migration-reviewer` too if any migration or model changed. Fix must-fix findings and rerun the gate.
5. **Ask Adam: commit + staging.** Show the commit message, file list, change level, and (for migrations) the new head revision. On yes: commit, then `git push origin HEAD:staging`.
6. **Staging migration.** Staging's Render Pre-Deploy Command runs `flask db upgrade` automatically. If there is a migration, ask Adam to confirm the staging deploy shows as live (a failed migration stops it), or to check `flask db current` on the staging shell shows the new head.
7. **Verify staging.** `curl -s https://rep-staging-backend.onrender.com/ping`, exercise the changed endpoints against staging where possible (staging only, never prod), and check the staging smoke tests' result. Report.
8. **Ask Adam: production.** Not on a Friday evening. Remind him of the deploy gap for L2 (guide §7). On yes: `git push origin Adam_July2025`.
9. **Prod migration.** After Render shows the deploy live, give Adam the prod Render-shell commands and the rollback (`flask db downgrade`, no argument). After he confirms, update "Current prod head" in CLAUDE.md (two places), commit that with his OK.
10. **Wrap up.** Summarize what shipped, what Adam should eyeball (iOS Messages/Writes/profile, Render logs), and anything left for later.

Extra context from Adam: $ARGUMENTS
