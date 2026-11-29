---
description: Run the web app gate (review + type check + build), then walk Adam through staging. Never touches the backend. Never pushes without approval.
---

Run the web ship flow for the current changes. Adam stays in the loop at every irreversible step.

1. **Scope check.** Run `git status` and `git diff --stat`. If anything outside `web-app/` changed (backend, migrations, iOS, Android, config), say so clearly and stop. Those need Adam's explicit decision and are not part of this flow.
2. **Review.** Launch the `web-reviewer` agent on the diff. Report its must-fix findings. If there are must-fix items, fix them (or hand them to `web-builder`) and review again.
3. **Gate, part 1.** Launch the `web-tester` agent for steps 1 and 2 only (type-check ratchet, build). Stop on any failure and report it.
4. **Ask Adam** whether to commit and push to `Adam_July2025` (show the proposed commit message and file list). Do nothing until he says yes.
5. **After he approves:** commit and push, then ask whether to fast-forward staging: `git push origin origin/Adam_July2025:refs/heads/staging`. Do nothing until he says yes.
6. **Gate, part 2.** Once staging has deployed (check `git ls-remote origin refs/heads/staging` matches, and give Vercel a minute), launch `web-tester` for step 3 (smoke tests against staging) and report.
7. **Stop.** Promoting to production is Adam's decision. Never deploy on a Friday evening. Summarize what passed and what he should still eyeball by hand.

Never run backend commands, never touch `Python_Backend/`, and never run `flask db`. Extra context from Adam: $ARGUMENTS
