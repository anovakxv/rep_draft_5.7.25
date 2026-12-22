---
description: End-of-session review. Writes an honest session note (what changed, mistakes, lessons, what was learned about the codebase) and folds the durable lessons into memory so the next session works better.
---

Wrap up this session for Adam. Be candid: the point is to get better at working on Rep, not to look good.

1. **Collect the facts** (don't rely on recollection alone):
   - Commits made this session: `git log --oneline` since the session's first commit, and which branches they're on (`git ls-remote origin refs/heads/Adam_July2025 refs/heads/staging`).
   - Anything uncommitted (`git status --short`) or pushed to staging but not production.
   - Any migration shipped, and whether Adam has run it on prod (current prod head is in CLAUDE.md).

2. **Write the session note** to
   `C:\Users\Stephanie\.claude\projects\c--Users-Stephanie-Desktop-Git-Rep-app-draft-1-my-ios-app\session-notes\YYYY-MM-DD-<short-topic>.md`
   (create the folder if needed; if that path doesn't exist on this machine, e.g. in a cloud session, put the note in your final message instead). Under about 60 lines, with these sections:
   - **Goal:** what Adam asked for, in one or two lines.
   - **Shipped:** commits and where each one is (local / staging / production), plus anything Adam must still do (env vars, Render shell, dashboard settings).
   - **Open:** unfinished work and the concrete next step.
   - **Mistakes and near misses:** what I got wrong or almost got wrong, what caught it (a test, CI, the reviewer agent, Adam), and how to avoid it next time. Include wrong assumptions, wasted steps and anything Adam had to correct.
   - **Lessons:** short rules that would have made this session faster or safer.
   - **Codebase understanding:** facts about Rep learned this session that aren't written down anywhere yet.

3. **Distill into memory.** For each lesson or codebase fact that should change how future sessions work:
   - Update the existing memory file that covers it, or create one (one fact per file, with frontmatter) and add a one-line pointer in `MEMORY.md`. Never duplicate an existing memory.
   - If it's project knowledge that belongs in the repo (CLAUDE.md, BACKEND_GUIDE.md, a script), propose the exact edit to Adam rather than leaving it only in memory.
   - Fix or delete any memory or doc that this session proved wrong.
   - Skip one-off details that won't matter next time.

4. **Report to Adam** in a few lines: what shipped, what's waiting on him, what's still open, the one or two most useful lessons, and the path of the note.

Extra context from Adam: $ARGUMENTS
