// PreToolUse guard for Claude Code in this repo.  Reads the hook JSON on stdin.
//
// Two modes:
//   normal  (project .claude/settings.json, main session): protected files -> ASK Adam every time.
//   strict  (subagents: --strict flag in their frontmatter, or the hook input carries an agent id):
//           file edits are only allowed inside web-app/ (minus config files) or outside the repo
//           entirely (scratch space); everything else is DENIED. Risky shell commands are DENIED.
//
// This is the "agents never touch the backend" guarantee. It is a guard rail, not a sandbox:
// a determined shell one-liner could in theory get around the Bash pattern checks, which is why the
// agents also have no Edit/Write on anything outside web-app/ and why Adam stays the one who
// commits, pushes and promotes.
import { readFileSync } from 'node:fs'
import path from 'node:path'

const strictFlag = process.argv.includes('--strict')

function respond(decision, reason) {
  process.stdout.write(
    JSON.stringify({
      hookSpecificOutput: {
        hookEventName: 'PreToolUse',
        permissionDecision: decision,
        permissionDecisionReason: reason,
      },
    }),
  )
  process.exit(0)
}

let input = {}
try {
  input = JSON.parse(readFileSync(0, 'utf8') || '{}')
} catch {
  if (strictFlag) respond('deny', 'Guard could not read the hook input; failing closed for subagents.')
  process.exit(0)
}

const strict = strictFlag || Boolean(input.agent_id || input.agent_type)
// Canonical form for comparisons: forward slashes, lowercase, and Git-Bash/WSL drive styles
// (/c/Users/..., /mnt/c/Users/...) rewritten to c:/Users/... so every spelling of the same
// path compares equal.
const norm = (p) =>
  p
    .replace(/\\/g, '/')
    .replace(/^\/(?:mnt\/|cygdrive\/)?([a-zA-Z])\//, (_, d) => `${d}:/`)
    .toLowerCase()
const rootRaw = process.env.CLAUDE_PROJECT_DIR || input.cwd || process.cwd()
const rootN = norm(rootRaw).replace(/\/+$/, '')

// Paths that need Adam's explicit say-so (mirrors CODEOWNERS + CLAUDE.md critical rules).
const PROTECTED = [
  /(^|\/)python_backend\//,
  /(^|\/)migrations\//,
  /(^|\/)my-android-app\//,
  /(^|\/)swift frontend\//,
  /(^|\/)repapp\.swift$/,
  /(^|\/)mainscreen\.swift$/,
  /(^|\/)procfile$/,
  /(^|\/)requirements\.txt$/,
  /(^|\/)render\.yaml$/,
  /(^|\/)package(-lock)?\.json$/,
  /(^|\/)vercel\.json$/,
  /(^|\/)\.github\//,
  /(^|\/)contributing\.md$/,
  /(^|\/)claude\.md$/,
  /(^|\/)\.claude\/(hooks\/|settings\.json|agents\/|commands\/)/,
  /(^|\/)\.env/,
]

function canonicalAbs(p) {
  // Resolve ".." segments and relative paths in the canonical form.
  const n = norm(p)
  const isAbs = /^[a-z]:\//.test(n) || n.startsWith('/')
  const joined = isAbs ? n : `${rootN}/${n}`
  return path.posix.normalize(joined)
}

function toRelative(p) {
  const abs = canonicalAbs(p)
  if (abs === rootN) return ''
  if (abs.startsWith(rootN + '/')) return abs.slice(rootN.length + 1)
  return null // outside the repo
}

function checkFile(filePath) {
  const rel = toRelative(filePath)
  const abs = canonicalAbs(filePath)
  // Defense in depth: protected names are blocked anywhere in the path, so a path-style
  // mismatch can never make a backend file look like "outside the repo".
  const protectedAnywhere = PROTECTED.some((re) => re.test(abs))
  if (rel === null && !protectedAnywhere) {
    // Genuinely outside the repo (scratch space). Fine for subagents and the main session.
    return
  }
  if (rel === null) {
    if (strict) respond('deny', `Subagents may not edit protected path "${abs}".`)
    respond('ask', `"${abs}" looks like a protected area (backend / migrations / iOS core / config). Confirm Adam wants this change.`)
  }
  const isProtected = protectedAnywhere
  if (strict) {
    if (isProtected) respond('deny', `Subagents may not edit protected file "${rel}". Report the need to Adam instead.`)
    if (!rel.startsWith('web-app/')) {
      respond('deny', `Subagents may only edit files inside web-app/ (tried "${rel}"). Backend, iOS, Android and config are Adam's.`)
    }
    return
  }
  if (isProtected) {
    respond('ask', `"${rel}" is a protected area (live backend / migrations / iOS core / config). Confirm Adam wants this change.`)
  }
}

const tool = input.tool_name
const ti = input.tool_input || {}

if (['Edit', 'Write', 'MultiEdit', 'NotebookEdit'].includes(tool)) {
  const target = ti.file_path || ti.notebook_path
  if (target) checkFile(String(target))
  process.exit(0)
}

if (tool === 'Bash' || tool === 'PowerShell') {
  const cmd = String(ti.command || '')

  // Always ask before touching the production database or deploy pipeline, even in the main session.
  const DB_OR_DEPLOY = /\b(flask\s+db\s+(upgrade|downgrade|stamp)|alembic\s+(upgrade|downgrade|stamp)|psql\b|pg_dump|pg_restore|render\s+(deploy|services))/i

  const STRICT_DENY = [
    [/\bgit\s+(push|commit|reset|rebase|merge|checkout\s+--|restore|clean|stash\s+drop|branch\s+-D|tag)\b/i, 'Subagents never commit, push or rewrite git history; Adam does that.'],
    [/\bgh\s+(pr\s+(merge|create)|release|workflow\s+run|api)\b/i, 'Subagents never merge PRs or trigger workflows.'],
    [DB_OR_DEPLOY, 'Subagents never touch the database or deploys.'],
    [/\bflask\b|\balembic\b|\bgunicorn\b/i, 'Subagents never run backend tooling.'],
    [/rep-june2025\.onrender\.com/i, 'Production backend is off limits to subagents. Staging only.'],
    [/\b(npm|npx|pnpm|yarn)\s+(install|i|add|uninstall|remove|update|upgrade)\s+\S/i, 'Subagents may not change dependencies (package.json is Adam-reviewed). Use npm ci / npx playwright only.'],
    [/(python_backend|migrations|my-android-app|swift frontend|repapp\.swift|mainscreen\.swift|procfile|requirements\.txt)[^|;&]*$/i, null], // handled below with write-verb check
  ]
  const WRITE_VERBS = /(>|>>|\btee\b|\bsed\s+-i|\bperl\s+-pi|\brm\b|\bmv\b|\bcp\b|\bdel\b|\bmove\b|\bcopy\b|\bRemove-Item\b|\bSet-Content\b|\bOut-File\b|\bAdd-Content\b|\bNew-Item\b)/i

  if (strict) {
    for (const [re, why] of STRICT_DENY) {
      if (re.test(cmd)) {
        if (why) respond('deny', why)
        if (WRITE_VERBS.test(cmd)) respond('deny', 'Subagents may not modify backend, iOS, Android or config paths from the shell.')
      }
    }
  } else if (DB_OR_DEPLOY.test(cmd)) {
    respond('ask', 'This touches the production database or deploy pipeline. Confirm Adam wants this exact command.')
  }
}

process.exit(0)
