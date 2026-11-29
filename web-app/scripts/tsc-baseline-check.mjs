// Type-check ratchet for the web app.
//
// The app has some long-standing vue-tsc errors. Rather than block every PR on them,
// we record them in tsc-baseline.txt and fail only on NEW ones.
//
//   node scripts/tsc-baseline-check.mjs            -> compare against the baseline (used by CI)
//   node scripts/tsc-baseline-check.mjs --update   -> rewrite the baseline (after fixing errors)
//
// An error is recorded as "path: TSxxxx" (no line numbers), so moving code around
// doesn't create noise, but a new kind of error in a file does.
import { spawnSync } from 'node:child_process'
import { existsSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const baselinePath = join(root, 'tsc-baseline.txt')
const update = process.argv.includes('--update')

const run = spawnSync('npx', ['vue-tsc', '--noEmit', '-p', 'tsconfig.app.json'], {
  cwd: root,
  encoding: 'utf8',
  shell: process.platform === 'win32',
  maxBuffer: 64 * 1024 * 1024,
})
if (run.error) {
  console.error('Could not run vue-tsc:', run.error.message)
  process.exit(2)
}

const output = `${run.stdout || ''}\n${run.stderr || ''}`
const found = new Set()
for (const line of output.split(/\r?\n/)) {
  const m = line.match(/^(.+?)\(\d+,\d+\): error (TS\d+):/)
  if (m) found.add(`${m[1].replace(/\\/g, '/')}: ${m[2]}`)
}
const current = [...found].sort()

if (update) {
  writeFileSync(baselinePath, current.join('\n') + (current.length ? '\n' : ''))
  console.log(`Baseline updated: ${current.length} known error signature(s).`)
  process.exit(0)
}

if (!existsSync(baselinePath)) {
  console.error('tsc-baseline.txt is missing. Run: node scripts/tsc-baseline-check.mjs --update')
  process.exit(2)
}
const known = new Set(readFileSync(baselinePath, 'utf8').split(/\r?\n/).filter(Boolean))
const added = current.filter((e) => !known.has(e))
const fixed = [...known].filter((e) => !found.has(e))

if (fixed.length) {
  console.log(`Nice: ${fixed.length} baseline error(s) no longer occur. Run with --update to shrink the baseline:`)
  fixed.forEach((e) => console.log(`  - ${e}`))
}
if (added.length) {
  console.error(`\n${added.length} NEW type error(s) not in the baseline:`)
  added.forEach((e) => console.error(`  + ${e}`))
  console.error('\nFull vue-tsc output for these files:')
  console.error(output.split(/\r?\n/).filter((l) => added.some((a) => l.startsWith(a.split(': ')[0]))).join('\n'))
  process.exit(1)
}
console.log(`Type check OK: no new errors (${current.length} known baseline error(s)).`)
