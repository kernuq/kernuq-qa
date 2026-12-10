#!/usr/bin/env node
/**
 * Verifies that no secret values from .env.local or common API key patterns
 * ever leak into tracked/archived files under runs/ or bugfix-ledger/.
 */
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const rootDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const envLocal = path.join(rootDir, '.env.local')

const secretValues = []
if (fs.existsSync(envLocal)) {
  for (const raw of fs.readFileSync(envLocal, 'utf8').split(/\r?\n/)) {
    const line = raw.trim()
    if (!line || line.startsWith('#') || !line.includes('=')) continue
    const val = line.slice(line.indexOf('=') + 1).trim().replace(/^['"]|['"]$/g, '')
    if (val.length >= 12) secretValues.push(val)
  }
}

const genericKeyRegexes = [
  /AIzaSy[0-9A-Za-z_-]{30,}/,
  /sk-or-v1-[0-9a-fA-F]{32,}/,
  /sk-[0-9A-Za-z]{28,}/,
  /KNQLIC1\.[A-Za-z0-9_-]{16,}/,
  /-----BEGIN (RSA |EC |OPENSSH |)PRIVATE KEY-----/,
  /\b(?!xxx@|qa\.ext\.)[A-Za-z0-9._%+-]+@(?:qq|163|126|gmail|outlook|hotmail)\.com\b/i,
]

const violations = []
const textExts = new Set(['.json', '.jsonl', '.md', '.html', '.txt', '.log', '.yaml', '.yml', '.js', '.mjs'])

function scan(dir) {
  if (!fs.existsSync(dir)) return
  for (const ent of fs.readdirSync(dir, { withFileTypes: true })) {
    if (ent.name === '.git' || ent.name === 'node_modules' || ent.name.startsWith('.env')) continue
    const full = path.join(dir, ent.name)
    if (ent.isDirectory()) {
      scan(full)
    } else if (ent.isFile() && textExts.has(path.extname(ent.name))) {
      const rel = path.relative(rootDir, full)
      const content = fs.readFileSync(full, 'utf8')
      for (const sv of secretValues) {
        if (content.includes(sv)) {
          violations.push(`[LITERAL_ENV_SECRET_LEAK] ${rel}`)
          break
        }
      }
      for (const re of genericKeyRegexes) {
        if (re.test(content)) {
          violations.push(`[TOKEN_PATTERN_LEAK] ${rel} matched ${re}`)
          break
        }
      }
    }
  }
}

scan(rootDir)

if (violations.length > 0) {
  console.error('QA Redaction Gate FAILED:')
  for (const v of violations) console.error('  -', v)
  process.exit(1)
}
console.log('ok: kernuq-qa redaction gate verified (zero leaked secrets across all artifacts)')
