#!/usr/bin/env node
import { spawnSync } from 'node:child_process'
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { homedir } from 'node:os'
import { join, resolve } from 'node:path'
import { parseArgs } from 'node:util'
import { parseMermaid, renderMermaidSVG } from 'beautiful-mermaid'
import { Resvg } from '@resvg/resvg-js'

const themes = {
  light: {
    bg: '#fbfcfd', fg: '#263442', line: '#798797', secondary: '#46576b',
    surface: '#f0f3f6', border: '#c5cfda', inner: '#dce3ea', header: '#e9eff5',
    classes: {
      blue: ['#deefff', '#9cc4fc', '#2c67c5'],
      green: ['#daf4e4', '#9dd8a5', '#2c6732'],
      orange: ['#fee7db', '#f6b48d', '#87401d'],
      red: ['#fee1e0', '#fc9592', '#911e1b'],
      purple: ['#efe5fe', '#c1a3f7', '#4e2f88'],
    },
  },
  dark: {
    bg: '#141a22', fg: '#f1f5fa', line: '#91a6bb', secondary: '#c3d0de',
    surface: '#202b39', border: '#425266', inner: '#3c4b60', header: '#29384a',
    classes: {
      blue: ['#1d2e3e', '#295088', '#ffffff'],
      green: ['#1d3827', '#35703e', '#ffffff'],
      orange: ['#442d21', '#95532c', '#ffffff'],
      red: ['#442626', '#9b3331', '#ffffff'],
      purple: ['#322841', '#593b8f', '#ffffff'],
    },
  },
}

function systemTheme() {
  if (process.platform !== 'darwin') return 'light'
  const result = spawnSync('/usr/bin/defaults', ['read', '-g', 'AppleInterfaceStyle'], { encoding: 'utf8' })
  return result.stdout?.trim() === 'Dark' ? 'dark' : 'light'
}

function prepareSource(input, theme) {
  const source = input.trim().replace(/\r\n?/g, '\n')
    .replace(/^~~~mermaid[ \t]*\n([\s\S]+)\n~~~$/i, '$1')
    .replace(/^\x60{3}mermaid[ \t]*\n([\s\S]+)\n\x60{3}$/i, '$1')
    .replace(/^\s*%%[^\n]*\n/gm, '').trim()
  const header = source.split('\n', 1)[0].trim()
  if (/^(?:sequenceDiagram|classDiagram|erDiagram|stateDiagram(?:-v2)?)$/i.test(header)) {
    return source
  }
  if (!/^(flowchart|graph)\s+(TD|TB|LR|RL|BT)$/i.test(header)) {
    throw new Error('请使用有方向的流程图、时序图、状态图、类图或 ER 图。其他类型可用原生 Mermaid。')
  }

  // The parser can read the hyphens in A-->B as part of a bare node ID.
  let chart = source.replace(/"[^"\n]*"|\[[^\]\n]*\]|\|[^|\n]*\||\w(?=-->|-\.->)/g,
    token => token.length === 1 ? token + ' ' : token)
  const graph = parseMermaid(chart)
  if (graph.nodes.size === 0 || /(?:-->|-\.->|==>)\s*$/m.test(chart)) {
    throw new Error('流程图缺少节点或箭头终点。请逐行写出连接。')
  }
  for (const name of new Set(graph.classAssignments.values())) {
    if (!Object.hasOwn(theme.classes, name) || graph.classDefs.has(name)) continue
    const [fill, stroke, color] = theme.classes[name]
    chart += '\n    classDef ' + name + ' fill:' + fill + ',stroke:' + stroke + ',color:' + color + ',stroke-width:1.15px'
  }
  return chart
}

// Convert the renderer's CSS variables to literal paint values for SVG viewers and resvg.
function staticSVG(source, theme) {
  const colors = {
    bg: theme.bg, fg: theme.fg, _text: theme.fg, '_text-sec': theme.secondary,
    '_text-muted': theme.secondary, '_text-faint': theme.line, _line: theme.line,
    _arrow: theme.line, '_node-fill': theme.surface, '_node-stroke': theme.border,
    '_group-fill': theme.bg, '_group-hdr': theme.header, '_inner-stroke': theme.inner,
    '_key-badge': theme.header,
  }
  const raw = renderMermaidSVG(source, {
    font: 'Hiragino Sans GB', padding: 26, nodeSpacing: 30, layerSpacing: 44,
  })
  const svg = raw
    .replace(/<style>[\s\S]*?<\/style>/, '<rect width="100%" height="100%" fill="' + theme.bg + '"/>')
    .replace(/(<svg [^>]*?) style="[^"]*"/, '$1 font-family="Hiragino Sans GB, PingFang SC, Microsoft YaHei, Noto Sans CJK SC, Noto Sans SC, sans-serif"')
    .replace(/(fill|stroke)="var\(--([\w-]+)\)"/g, (match, attr, key) => {
      if (!Object.hasOwn(colors, key)) throw new Error('未知的图表颜色变量 ' + key)
      return attr + '="' + colors[key] + '"'
    })
    .replace(/(data-shape="rectangle">\s*<rect [^>]*?)rx="0" ry="0"/g, '$1rx="10" ry="10"')
    .replace(/(class="edge-label"[^>]*>\s*<rect [^>]*?)rx="2" ry="2"/g, '$1rx="8" ry="8"')
    .replaceAll('font-style="italic"', 'font-style="normal"')
  const unsafeTag = /<(?:script|foreignObject|image|iframe|style|a)\b|<[^>]*\s(?:on\w+|(?:xlink:)?href)\s*=/i
  const externalPaint = /<[^>]*url\(\s*["']?(?:https?:|file:|data:|\/\/)/i
  if (!svg.includes('<text ') || unsafeTag.test(svg) || externalPaint.test(svg)) {
    throw new Error('请使用带文字的静态图形和本地纯色样式。')
  }
  return svg
}

function toPNG(svg) {
  const fonts = [
    '/System/Library/Fonts/Hiragino Sans GB.ttc',
    '/System/Library/Fonts/STHeiti Medium.ttc',
    '/Library/Fonts/Arial Unicode.ttf',
  ].filter(existsSync)
  const [, width, height] = svg.match(/viewBox="0 0 ([\d.]+) ([\d.]+)"/)
  const zoom = Math.min(2.5, 4800 / Math.max(Number(width), Number(height)))
  const image = new Resvg(svg, {
    fitTo: { mode: 'zoom', value: zoom },
    font: {
      fontFiles: fonts, loadSystemFonts: fonts.length === 0,
      defaultFontFamily: fonts.length ? 'Hiragino Sans GB' : 'sans-serif',
    },
  })
  return image.render().asPng()
}

function main() {
  const codexHome = process.env.CODEX_HOME || join(homedir(), '.codex')
  const { values, positionals } = parseArgs({
    allowPositionals: true,
    options: {
      theme: { type: 'string', default: 'auto' },
      'out-dir': { type: 'string', default: join(codexHome, 'visualizations', 'mermaid') },
    },
  })
  const mode = values.theme === 'auto' ? systemTheme() : values.theme
  if (!Object.hasOwn(themes, mode) || positionals.length > 1) {
    throw new Error('用法：node render.mjs [图表.mmd] [--theme auto|light|dark] [--out-dir 目录]')
  }
  const input = readFileSync(positionals[0] ?? 0, 'utf8')
  const source = prepareSource(input, themes[mode])
  const svg = staticSVG(source, themes[mode])
  const png = toPNG(svg)
  const root = resolve(values['out-dir'])
  mkdirSync(root, { recursive: true })
  const folder = mkdtempSync(join(root, 'diagram-'))
  const paths = {}
  try {
    for (const [ext, data] of Object.entries({ mmd: source + '\n', svg, png })) {
      paths[ext] = join(folder, 'diagram.' + ext)
      writeFileSync(paths[ext], data)
    }
  } catch (error) {
    rmSync(folder, { recursive: true, force: true })
    throw error
  }
  console.log(JSON.stringify({ theme: mode, ...paths }))
}

try {
  main()
} catch (error) {
  console.error(error.message)
  process.exitCode = 1
}
