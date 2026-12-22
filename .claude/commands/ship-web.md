---
description: Quick web ship - scope check, one code review, then commit and push (staging + production). Type check, build and smoke tests run automatically in CI after the push. Never touches the backend.
---

Ship the current web changes. Adam wants this fast: one review, then push. Don't add extra checks.

1. **Scope check.** `git status` and `git diff --stat`. If anything outside `web-app/` changed (backend, migrations, iOS, Android, config), say so and stop; that's `/ship-backend` territory. Not on a Friday evening.
2. **Quick review.** Launch the `web-reviewer` agent on the diff. Fix must-fix findings yourself (no re-review unless the fix is large). Mention nice-to-haves briefly; don't block on them.
3. **Commit and push.** Commit with a clear message, then `git push origin HEAD:staging` and `git push origin Adam_July2025` (the guard hook asks Adam to confirm the production push; that prompt is his approval). If staging has commits that aren't in HEAD (`git log --oneline HEAD..origin/staging`), push only to production and tell Adam staging was skipped; never force-push.
4. **Report** in a few lines: what shipped, and what to eyeball on repsomething.com. CI then runs on its own: `web-ci` (type check + build) on the push and `staging-smoke` after the staging deploy. If Adam asks, or something looks off, check their status.

Optional, only when Adam asks or for a big visual rework: before/after screenshots with `cd web-app/e2e && node shots.mjs --label <name> <routes>` (staging data, never production).

Never run backend commands, never touch `Python_Backend/`, and never run `flask db`. Extra context from Adam: $ARGUMENTS
