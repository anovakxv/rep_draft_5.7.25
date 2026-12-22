---
description: Run the web app gate (look + review + type check + build), ship to STAGING, verify there, then ask Adam before production. Never touches the backend. Never pushes without approval.
---

Run the web ship flow for the current changes. Staging first, production last. Adam stays in the loop at every irreversible step.

1. **Scope check.** Run `git status` and `git diff --stat`. If anything outside `web-app/` changed (backend, migrations, iOS, Android, config), say so clearly and stop. Those need Adam's explicit decision and are not part of this flow (`/ship-backend` covers backend + web together).
2. **Look at it.** For any visual or layout change, run `cd web-app/e2e && node shots.mjs --label after <changed routes>`, which takes phone (390px) and desktop (1440px) screenshots against staging data. Open the PNGs, check them yourself (spacing, overflow, alignment, text cut off, both layouts), and show Adam the paths, side by side with the `before` set if one was taken at the start. If no `before` set exists, take one from the staging site: `node shots.mjs --label before --base https://rep-staging-vercel.vercel.app <routes>` (staging = production code when nothing is waiting on staging). Fix what looks wrong before going on.
3. **Review.** Launch the `web-reviewer` agent on the diff. Report its must-fix findings. If there are must-fix items, fix them (or hand them to `web-builder`) and review again.
4. **Gate, part 1.** Launch the `web-tester` agent for steps 1 and 2 only (type-check ratchet, build). Stop on any failure and report it.
5. **Check staging is free.** `git fetch origin` then `git log --oneline HEAD..origin/staging`. If staging has commits that are not in HEAD (someone's unshipped work, e.g. backend waiting for prod), stop and ask Adam: never force-push staging.
6. **Ask Adam: commit + staging.** Show the commit message and file list. Do nothing until he says yes. Then commit and `git push origin HEAD:staging`. This does not touch production.
7. **Gate, part 2 (staging).** Wait for Vercel's staging deploy (`git ls-remote origin refs/heads/staging` matches HEAD, then give it a minute or two). Launch `web-tester` for step 3 (smoke tests against staging); the `staging-smoke` GitHub workflow also runs them on deploy. Give Adam the staging link and the exact pages to eyeball: https://rep-staging-vercel.vercel.app
8. **Ask Adam: production.** Not on a Friday evening. Do nothing until he says yes. Then `git push origin Adam_July2025` (the guard hook will ask him to confirm too). Vercel deploys repsomething.com.
9. **Wrap up.** Summarize what shipped where, and what he should eyeball on repsomething.com.

Never run backend commands, never touch `Python_Backend/`, and never run `flask db`. Extra context from Adam: $ARGUMENTS
