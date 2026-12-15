import { spawnSync } from 'node:child_process'
import {
  appendFileSync, copyFileSync, existsSync, lstatSync, mkdirSync, mkdtempSync,
  readFileSync, renameSync, rmSync,
} from 'node:fs'
import { homedir, tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const source = dirname(fileURLToPath(import.meta.url))
const name = 'beautiful-mermaid'
const personal = join(homedir(), '.agents', 'skills')
const codex = resolve(process.env.CODEX_HOME || join(homedir(), '.codex'))
const files = ['SKILL.md', 'agents/openai.yaml', 'install.mjs', 'mermaid-rules.md', 'scripts/package.json',
  'scripts/package-lock.json', 'scripts/render.mjs']
const args = process.argv.slice(2)
const stat = path => lstatSync(path, { throwIfNoEntry: false })

function smokeTest(folder) {
  const output = mkdtempSync(join(tmpdir(), 'mermaid-check-'))
  try {
    const result = spawnSync(process.execPath, ['scripts/render.mjs', '--out-dir', output], {
      cwd: folder, input: 'flowchart LR\n  A["开始"] --> B["完成"]:::green\n', encoding: 'utf8',
    })
    if (result.status !== 0) throw new Error(result.stderr || result.error?.message || '渲染测试失败。')
    const paths = JSON.parse(result.stdout)
    if (!['png', 'svg', 'mmd'].every(key => stat(paths[key])?.size > 0)) {
      throw new Error('没有生成完整的 PNG、SVG、MMD。')
    }
  } finally {
    rmSync(output, { recursive: true, force: true })
  }
}

function prepareRenderer(folder) {
  // The Codex skill installer copies the source files without npm dependencies.
  const cwd = join(folder, 'scripts')
  if (!stat(join(cwd, 'node_modules'))) {
    const flags = ['ci', '--include=optional', '--ignore-scripts', '--no-audit', '--no-fund']
    console.log('正在安装渲染依赖，首次安装可能需要联网。')
    const result = process.platform === 'win32'
      ? spawnSync('cmd.exe', ['/d', '/c', 'npm.cmd', ...flags], { cwd, stdio: 'inherit' })
      : spawnSync('npm', flags, { cwd, stdio: 'inherit' })
    if (result.status !== 0) throw new Error('依赖安装失败。请检查 npm、网络和软件源配置。')
  }
  smokeTest(folder)
}

function install() {
  const target = join(personal, name)
  const other = join(codex, 'skills', name)
  for (const location of new Set([target, other])) {
    if (!stat(location)) continue
    const same = files.every(file => existsSync(join(location, file)) &&
      readFileSync(join(location, file)).equals(readFileSync(join(source, file))))
    if (!same) throw new Error('已有不同版本，已保留原文件。请先核对该目录：' + location)
    prepareRenderer(location)
    console.log('技能已就绪，渲染测试通过。技能目录为 ' + location)
    return
  }

  mkdirSync(personal, { recursive: true })
  const work = mkdtempSync(join(dirname(personal), '.mermaid-setup-'))
  try {
    for (const file of files) {
      mkdirSync(dirname(join(work, file)), { recursive: true })
      copyFileSync(join(source, file), join(work, file))
    }
    prepareRenderer(work)
    if (stat(target)) throw new Error('发现同名目录，未覆盖已有文件。')
    renameSync(work, target)
    console.log('已安装并通过渲染测试。技能目录为 ' + target)
  } finally {
    if (stat(work)) rmSync(work, { recursive: true, force: true })
  }
}

function addRules() {
  const path = join(codex, 'AGENTS.md')
  const override = join(codex, 'AGENTS.override.md')
  if (stat(override) && readFileSync(override, 'utf8').trim()) {
    console.warn('全局覆盖文件已启用，未修改规则。请按需把 mermaid-rules.md 合并到 ' + override)
    return
  }
  const existing = stat(path)
  if (existing && !existing.isFile()) {
    console.warn('全局指令是链接或特殊文件，未修改。请手动合并 mermaid-rules.md 到 ' + path)
    return
  }
  const current = existing ? readFileSync(path, 'utf8') : ''
  const rules = readFileSync(join(source, 'mermaid-rules.md'), 'utf8').trim()
  if (current.replace(/\r\n/g, '\n').includes(rules.replace(/\r\n/g, '\n'))) {
    console.log('已存在相同绘图规则。')
    return
  }
  if (/mermaid/i.test(current)) {
    console.warn('已有 Mermaid 相关指令，未修改。请按需把 mermaid-rules.md 合并到 ' + path)
    return
  }
  mkdirSync(codex, { recursive: true })
  const separator = !current ? '' : current.endsWith('\n') ? '\n' : '\n\n'
  appendFileSync(path, separator + rules + '\n', { encoding: 'utf8', mode: 0o600 })
  console.log('已追加绘图规则，原有指令保留。文件为 ' + path)
}

try {
  if (args.includes('--help') || args.includes('-h')) {
    console.log('node install.mjs               安装个人技能并验证渲染\nnode install.mjs --with-rules  同时添加全局绘图规则')
  } else {
    if (args.some(arg => arg !== '--with-rules')) throw new Error('用法：node install.mjs [--with-rules]')
    install()
    if (args.includes('--with-rules')) addRules()
    console.log('在 Codex 新对话中输入 $beautiful-mermaid 帮我画一张登录流程图。')
  }
} catch (error) {
  console.error(error.message)
  process.exitCode = 1
}
