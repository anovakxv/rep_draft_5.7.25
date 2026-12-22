// PreToolUse guard for Claude Code in this repo.  Reads the hook JSON on stdin.
//
// Two modes:
//   normal  (project .claude/settings.json, main session): Claude may build across the repo,
//           including the backend. Adam is ASKED at the moments that reach production:
//             - ANY git push to Adam_July2025/master (prod: Vercel web + Render backend), with the
//               backend files and migrations it carries called out,
//             - any push to a prod branch on Friday evening, and any force push,
//             - a database command (flask db upgrade/downgrade/stamp, psql, pg_dump...) that is not
//               aimed at a local database, or anything mentioning a Render database host,
//             - editing a migration file that is already committed (applied migrations are history),
//             - editing deploy config (Procfile, requirements, runtime), iOS core files, the guard itself.
//   strict  (subagents: --strict flag in their frontmatter, or the hook input carries an agent id):
//           file edits only inside web-app/ (minus config) or outside the repo; risky shell
//           commands DENIED. Subagents never touch the backend, git history or deploys.
//
// A guard rail, not a sandbox: shell pattern checks can't be airtight. The real backstops are
// CI (web + backend), the staging-first flow, and Adam running every prod migration himself.
import { readFileSync } from 'node:fs'
import { execFileSync } from 'node:child_process'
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

function git(args) {
  try {
    return execFileSync('git', args, {
      cwd: rootRaw,
      encoding: 'utf8',
      stdio: ['ignore', 'pipe', 'ignore'],
      timeout: 8000,
    }).trim()
  } catch {
    return null
  }
}

// Subagents: anything here is off limits (mirrors CODEOWNERS + CLAUDE.md critical rules).
const STRICT_PROTECTED = [
  /(^|\/)python_backend\//,
  /(^|\/)migrations\//,
  /(^|\/)my-android-app\//,
  /(^|\/)swift frontend\//,
  /(^|\/)repapp\.swift$/,
  /(^|\/)mainscreen\.swift$/,
  /(^|\/)procfile$/,
  /(^|\/)requirements[^/]*\.txt$/,
  /(^|\/)runtime\.txt$/,
  /(^|\/)render\.yaml$/,
  /(^|\/)package(-lock)?\.json$/,
  /(^|\/)vercel\.json$/,
  /(^|\/)\.github\//,
  /(^|\/)contributing\.md$/,
  /(^|\/)claude\.md$/,
  /(^|\/)\.claude\/(hooks\/|settings\.json|agents\/|commands\/)/,
  /(^|\/)\.env/,
]

// Main session: edits that still need Adam's explicit OK.
const MAIN_ASK = [
  [/(^|\/)repapp\.swift$/, 'RepApp.swift is the iOS app entry point (CLAUDE.md: never modify without explicit instruction).'],
  [/(^|\/)mainscreen\.swift$/, 'MainScreen.swift is iOS tab navigation (CLAUDE.md: never modify without explicit instruction).'],
  [/(^|\/)procfile$/, 'Procfile controls how the production backend starts.'],
  [/(^|\/)requirements\.txt$/, 'requirements.txt changes what production installs on the next Render deploy.'],
  [/(^|\/)runtime\.txt$/, 'runtime.txt changes the production Python version.'],
  [/(^|\/)render\.yaml$/, 'render.yaml changes Render service configuration.'],
  [/(^|\/)\.claude\/(hooks\/|settings\.json)/, 'This is the safety guard itself.'],
  [/(^|\/)\.github\/codeowners$/, 'CODEOWNERS controls who must review protected areas.'],
  [/(^|\/)\.env/, 'Environment files can hold secrets.'],
]

function canonicalAbs(p) {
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

function isCommittedMigration(rel, rawPath) {
  if (!/(^|\/)migrations\/versions\/[^/]+\.py$/.test(rel)) return false
  // Tracked in git = already part of history (and possibly applied on staging/prod).
  return git(['ls-files', '--error-unmatch', rawPath]) !== null
}

function checkFile(filePath) {
  const rel = toRelative(filePath)
  const abs = canonicalAbs(filePath)

  if (strict) {
    const protectedAnywhere = STRICT_PROTECTED.some((re) => re.test(abs))
    if (rel === null && !protectedAnywhere) return // genuinely outside the repo (scratch space)
    if (protectedAnywhere) respond('deny', `Subagents may not edit protected path "${rel ?? abs}". Report the need to Adam instead.`)
    if (!rel.startsWith('web-app/')) {
      respond('deny', `Subagents may only edit files inside web-app/ (tried "${rel}"). Backend, iOS, Android and config are not theirs.`)
    }
    return
  }

  // Main session
  for (const [re, why] of MAIN_ASK) {
    if (re.test(abs)) respond('ask', `${why} Confirm Adam wants this change.`)
  }
  if (rel !== null && isCommittedMigration(rel, filePath)) {
    respond(
      'ask',
      `"${rel}" is a committed migration. Applied migrations are history: write a NEW migration instead. Only edit this if Adam confirms it was never applied anywhere.`,
    )
  }
}

// ---------- shell commands ----------

const PROD_BRANCH = /^(refs\/heads\/)?(adam_july2025|master)$/i

function fridayEvening() {
  const d = new Date()
  return d.getDay() === 5 && d.getHours() >= 15
}

function checkPushSegment(seg) {
  const m = seg.match(/\bgit\s+(?:-C\s+\S+\s+)?push\b(.*)$/i)
  if (!m) return
  const rest = m[1]
  if (/\s(-f|--force|--force-with-lease)\b/.test(' ' + rest) || /\s\+\S/.test(' ' + rest)) {
    respond('ask', 'Force push rewrites shared history. Confirm Adam wants this exact command.')
  }
  const toks = rest
    .trim()
    .split(/\s+/)
    .map((t) => t.replace(/^['"]|['"]$/g, ''))
    .filter((t) => t && !t.startsWith('-'))
  let refspecs = toks.slice(1) // toks[0] is the remote
  const current = git(['rev-parse', '--abbrev-ref', 'HEAD'])
  if (refspecs.length === 0) refspecs = [current || 'HEAD']

  for (const rs of refspecs) {
    const clean = rs.replace(/^\+/, '')
    let [src, dst] = clean.includes(':') ? clean.split(':') : [clean, clean]
    if (!src) continue // deleting a remote ref is covered by GitHub protections; not a deploy
    if (dst === 'HEAD') dst = current
    const dstName = String(dst || '').replace(/^refs\/heads\//, '').replace(/^origin\//, '')
    if (!PROD_BRANCH.test(dstName)) continue

    // Every push to a prod branch asks: web changes go live on repsomething.com (Vercel) and
    // backend changes on Render. It should already have been on staging.
    const reasons = [`This push deploys to PRODUCTION (${dstName}: Vercel web + Render backend).`]
    const changed = git(['diff', '--name-only', `origin/${dstName}..${src}`]) || ''
    const files = changed.split('\n').filter(Boolean)
    const backendFiles = files.filter((f) => /^my-ios-app\/python_backend\//i.test(f))
    const webFiles = files.filter((f) => /^web-app\//i.test(f))
    if (backendFiles.length) {
      const migrations = backendFiles.filter((f) => /\/migrations\/versions\//i.test(f))
      reasons.push(
        `It includes ${backendFiles.length} BACKEND file(s)` +
          (migrations.length ? `, including ${migrations.length} MIGRATION file(s) that Adam must then run on the Render shell` : '') +
          '. It should already have passed the backend gate and staging.',
      )
    }
    if (webFiles.length) reasons.push(`It includes ${webFiles.length} web-app file(s); they should already have been checked on staging.`)
    if (fridayEvening()) reasons.push('It is Friday evening (CLAUDE.md: never deploy on Friday evenings).')
    respond('ask', reasons.join(' ') + ' Confirm Adam wants this push.')
  }
}

if (['Edit', 'Write', 'MultiEdit', 'NotebookEdit'].includes(input.tool_name)) {
  const ti = input.tool_input || {}
  const target = ti.file_path || ti.notebook_path
  if (target) checkFile(String(target))
  process.exit(0)
}

if (input.tool_name === 'Bash' || input.tool_name === 'PowerShell') {
  const cmd = String((input.tool_input || {}).command || '')

  const DB_CMD = /\b(flask\s+db\s+(upgrade|downgrade|stamp|merge)|alembic\s+(upgrade|downgrade|stamp)|psql\b|pg_dump|pg_restore|render\s+(deploy|services))/i
  const LOCAL_DB = /(localhost|127\.0\.0\.1|sqlite)/i
  const PROD_DB_HOST = /(render\.com|\bdpg-[a-z0-9]{6,})/i

  if (strict) {
    const STRICT_DENY = [
      [/\bgit\s+(push|commit|reset|rebase|merge|checkout\s+--|restore|clean|stash\s+drop|branch\s+-D|tag)\b/i, 'Subagents never commit, push or rewrite git history; Adam does that.'],
      [/\bgh\s+(pr\s+(merge|create)|release|workflow\s+run|api)\b/i, 'Subagents never merge PRs or trigger workflows.'],
      [DB_CMD, 'Subagents never touch databases or deploys.'],
      [PROD_DB_HOST, 'Subagents never touch Render databases.'],
      [/\bflask\b|\balembic\b|\bgunicorn\b/i, 'Subagents never run backend tooling.'],
      [/rep-june2025\.onrender\.com/i, 'Production backend is off limits to subagents. Staging only.'],
      [/\b(npm|npx|pnpm|yarn)\s+(install|i|add|uninstall|remove|update|upgrade)\s+\S/i, 'Subagents may not change dependencies. Use npm ci / npx playwright only.'],
      [/\bpip\s+install\b/i, 'Subagents may not install packages.'],
    ]
    const PATHY = /(python_backend|migrations|my-android-app|swift frontend|repapp\.swift|mainscreen\.swift|procfile|requirements[^\s]*\.txt)/i
    const WRITE_VERBS = /(>|>>|\btee\b|\bsed\s+-i|\bperl\s+-pi|\brm\b|\bmv\b|\bcp\b|\bdel\b|\bmove\b|\bcopy\b|\bRemove-Item\b|\bSet-Content\b|\bOut-File\b|\bAdd-Content\b|\bNew-Item\b)/i
    for (const [re, why] of STRICT_DENY) if (re.test(cmd)) respond('deny', why)
    if (PATHY.test(cmd) && WRITE_VERBS.test(cmd)) respond('deny', 'Subagents may not modify backend, iOS, Android or config paths from the shell.')
    process.exit(0)
  }

  // Main session
  if (PROD_DB_HOST.test(cmd)) {
    respond('ask', 'This command references a Render database host (production or staging data). Confirm Adam wants this exact command.')
  }
  if (DB_CMD.test(cmd) && !LOCAL_DB.test(cmd)) {
    respond('ask', 'Database command not aimed at a local database. Prod/staging migrations are run by Adam on the Render shell. Confirm this exact command.')
  }
  for (const seg of cmd.split(/&&|\|\||;|\n|\|/)) checkPushSegment(seg)
}

process.exit(0)
