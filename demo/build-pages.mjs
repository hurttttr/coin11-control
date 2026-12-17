/**
 * 构建「纯静态演示站」（GitHub Pages 用）。
 *
 * 做三件事：
 *   1. 用 vite 打前端，base 指向 Pages 子路径（默认 /coin11-control/）
 *   2. 往 index.html 里注入 mock/browser-mock.js —— 它在应用脚本之前执行，
 *      把 fetch 与 WebSocket 换成浏览器内的假后端（画面用 canvas 现画）
 *   3. 复制 index.html 为 404.html，让 /device/xxx 这类深链接刷新时不 404
 *
 * 用法：
 *   node demo/build-pages.mjs                 # 输出到 demo/.site
 *   PAGES_BASE=/ node demo/build-pages.mjs    # 部署在域名根目录时
 */

import { spawnSync } from 'node:child_process'
import { cpSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const repoRoot = resolve(here, '..')
const frontendDir = join(repoRoot, 'frontend')
const outDir = join(here, '.site')
const { version } = JSON.parse(readFileSync(join(frontendDir, 'package.json'), 'utf-8'))
const base = process.env.PAGES_BASE || '/coin11-control/'

console.log(`[pages] base=${base} out=${outDir}`)

if (existsSync(outDir)) rmSync(outDir, { recursive: true, force: true })
mkdirSync(outDir, { recursive: true })

// 1. 构建前端（vue-tsc + vite），CLI 参数覆盖 vite.config.ts 里的 outDir
const build = spawnSync(
  process.platform === 'win32' ? 'npm.cmd' : 'npm',
  ['run', 'build', '--', `--base=${base}`, `--outDir=${outDir}`],
  {
    cwd: frontendDir,
    stdio: 'inherit',
    env: { ...process.env, VITE_WS_TOKEN: 'demo-static' },
    shell: process.platform === 'win32',
  },
)
if (build.status !== 0) {
  console.error('[pages] 前端构建失败')
  process.exit(build.status ?? 1)
}

// 2. 注入 mock（经典 script，位于 head 内、模块脚本之前，保证先于应用执行）
const indexPath = join(outDir, 'index.html')
let html = readFileSync(indexPath, 'utf-8')
const tag = `<script>window.__DEMO_VERSION__=${JSON.stringify(version)};window.__DEMO_BASE__=${JSON.stringify(base)};</script>\n    <script src="${base}mock.js?v=${version}"></script>`
if (!html.includes('mock.js')) {
  html = html.replace('</head>', `  ${tag}\n  </head>`)
  writeFileSync(indexPath, html, 'utf-8')
  console.log('[pages] 已注入 mock.js')
}
cpSync(join(here, 'mock', 'browser-mock.js'), join(outDir, 'mock.js'))

// 3. SPA 深链接兜底 + 关闭 Jekyll
cpSync(indexPath, join(outDir, '404.html'))
writeFileSync(join(outDir, '.nojekyll'), '')

const assets = existsSync(join(outDir, 'assets'))
console.log(`[pages] 完成：${assets ? 'assets 已生成' : '⚠️ 未找到 assets'}`)
