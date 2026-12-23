<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { storeToRefs } from 'pinia'
import { useNetworkStore } from '@/stores/network'
import type { NetworkPreset, NetworkTestResult } from '@/types'

/*
 * 「网络与加速」设置面板。
 *
 * 三块配置作用于容器内的对外请求（互不重叠）：
 *   代理      → git / pip 子进程都带 HTTP(S)_PROXY + NO_PROXY
 *   GitHub 加速 → 把 github.com 地址改写成 前缀式镜像（ghfast.top 这类）
 *   pip 加速   → 脚本依赖按需安装时用哪个索引（关掉 = 官方 PyPI）
 *
 * 之所以拆成独立组件：SettingsView 还要放自动任务与系统信息，
 * 三者互不相干，拆开后各自好读也好测。
 */
const store = useNetworkStore()
const {
  settings,
  effective,
  repo,
  presets,
  loading,
  saving,
  saveError,
  applied,
  tests,
  deps,
  depsError,
} = storeToRefs(store)

const proxyTest = computed(() => tests.value.proxy ?? null)
const githubTest = computed(() => tests.value.github ?? null)
const pipTest = computed(() => tests.value.pip ?? null)

type PresetKind = 'github' | 'pip'
type TestState = NetworkTestResult | 'running' | null

/** GitHub 预设前面补一个"直连"项，方便和加速前缀对比延迟 */
const githubPresetOptions = computed<NetworkPreset[]>(() => [
  { name: '直连 GitHub', url: '' },
  ...(presets.value?.github_mirrors ?? []),
])
const pipPresetOptions = computed<NetworkPreset[]>(() => presets.value?.pip_indexes ?? [])

function presetKey(kind: PresetKind, url: string): string {
  return `preset:${kind}:${url}`
}

function presetState(kind: PresetKind, url: string): TestState {
  return tests.value[presetKey(kind, url)] ?? null
}

function customState(kind: PresetKind): TestState {
  return tests.value[`custom:${kind}`] ?? null
}

function testText(state: TestState): string {
  if (!state) return '点击测速'
  if (state === 'running') return '测速中…'
  return `${state.ok ? '✓' : '✗'} ${state.elapsed_ms}ms`
}

function testClass(state: TestState): string {
  if (!state || state === 'running') return ''
  return state.ok ? 'ok' : 'bad'
}

function testDetail(state: TestState): string {
  return state && state !== 'running' ? state.detail : ''
}

/** 依赖状态文案：把后端状态词翻译成人话 */
const depsLabel = computed(() => {
  const status = deps.value?.status
  if (!status || status === 'unknown') return '未检测'
  if (status === 'ready') return '已就绪'
  if (status === 'missing') return '未安装'
  if (status === 'installing') return '安装中…'
  if (status === 'disabled') return '已关闭自动安装'
  if (status === 'error') return '安装失败'
  return status
})

const depsHint = computed(() => {
  if (deps.value?.installing) return '依赖正在下载，进度可在任务日志里看到'
  if (deps.value?.status === 'ready') return deps.value.message || '任务脚本可以直接运行'
  if (deps.value?.status === 'missing') return '镜像未内置，首次跑任务会自动下载（约 1.5 GB）'
  if (deps.value?.status === 'error') return deps.value.message || '上次安装失败，可重新触发'
  return '精简镜像 / 上游新增依赖时，首次跑任务会自动下载到数据卷'
})

function resetToDefaults(): void {
  if (!effective.value) return
  settings.value.github.mirror = effective.value.defaults.github_mirror
  settings.value.proxy.no_proxy = effective.value.defaults.no_proxy
  settings.value.pip.index_url = ''
}

function testResult(which: 'proxy' | 'github' | 'pip'): string {
  const state = tests.value[which]
  if (!state) return ''
  if (state === 'running') return '测试中…'
  return `${state.ok ? '✓ 可用' : '✗ 失败'}（${state.elapsed_ms} ms）${state.detail}`
}

async function testTarget(which: 'proxy' | 'github' | 'pip'): Promise<void> {
  // 代理与 GitHub 加速打的都是 GitHub 连通性，但结果分开显示；pip 打索引源
  await store.runTest(which === 'pip' ? 'pip' : 'github', which)
}

/** 点击预设：填入输入框，同时用版本检查/索引真实地址测一次延迟 */
async function choosePreset(kind: PresetKind, url: string): Promise<void> {
  if (kind === 'github') settings.value.github.mirror = url
  else settings.value.pip.index_url = url
  await store.runTest(kind, presetKey(kind, url), url)
}

async function testAllPresets(kind: PresetKind): Promise<void> {
  const options = kind === 'github' ? githubPresetOptions.value : pipPresetOptions.value
  await Promise.all(options.map((p) => store.runTest(kind, presetKey(kind, p.url), p.url)))
}

/** 自定义地址测速：不需要先保存，直接测输入框里的内容 */
async function testCustom(kind: PresetKind): Promise<void> {
  const url =
    kind === 'github' ? settings.value.github.mirror : settings.value.pip.index_url
  await store.runTest(kind, `custom:${kind}`, url ?? '')
}

onMounted(() => {
  void store.load()
  void store.loadDeps()
})
</script>

<template>
  <section class="card network-card">
    <header class="card-head">
      <div>
        <h2 class="card-title">网络与加速</h2>
        <p class="card-desc">
          作用于容器内的对外请求：拉取任务脚本仓库、下载脚本依赖。保存后立即生效，无需重启容器。
        </p>
      </div>
      <span v-if="effective" class="badge-soft">
        {{ effective.proxy_enabled ? '代理已启用' : '直连' }}
      </span>
    </header>

    <div v-if="loading && !store.loaded" class="loading-row">加载中…</div>

    <!-- 读取失败：仍然渲染表单（用默认值），但明确提示"当前显示的可能不是已保存的设置" -->
    <div v-else-if="store.error" class="inline-warning" role="alert">
      {{ store.error }}（下方为默认值，保存会覆盖原有设置）
    </div>

    <div v-if="!loading || store.loaded" class="tiles">
      <!-- ── 代理 ── -->
      <div :class="['tile', { active: store.proxyActive }]">
        <div class="tile-head">
          <div class="tile-title">
            <span class="tile-icon">⇄</span>
            <div>
              <h3>HTTP / SOCKS 代理</h3>
              <p>git 与 pip 的所有对外请求都走代理</p>
            </div>
          </div>
          <label class="switch" :title="store.proxyActive ? '关闭代理' : '启用代理'">
            <input
              v-model="settings.proxy.enabled"
              class="toggle-proxy"
              type="checkbox"
              :aria-label="'启用代理'"
            />
            <span class="knob" />
          </label>
        </div>

        <div class="fields" :class="{ dim: !store.proxyActive }">
          <label class="field">
            <span class="field-label">HTTP 代理</span>
            <input
              v-model="settings.proxy.http_proxy"
              class="text-input proxy-http"
              type="text"
              spellcheck="false"
              autocomplete="off"
              :disabled="!store.proxyActive"
              placeholder="http://192.168.1.2:7890"
            />
          </label>
          <label class="field">
            <span class="field-label">HTTPS 代理</span>
            <input
              v-model="settings.proxy.https_proxy"
              class="text-input proxy-https"
              type="text"
              spellcheck="false"
              autocomplete="off"
              :disabled="!store.proxyActive"
              placeholder="留空则复用 HTTP 代理"
            />
          </label>
          <label class="field">
            <span class="field-label">不走代理</span>
            <input
              v-model="settings.proxy.no_proxy"
              class="text-input proxy-no"
              type="text"
              spellcheck="false"
              autocomplete="off"
              :disabled="!store.proxyActive"
              placeholder="localhost,127.0.0.1,192.168.31.0/24"
            />
            <span class="field-hint">内网手机与 NAS 必须排除，否则连不上设备</span>
          </label>
        </div>

        <div class="tile-foot">
          <button
            class="btn-ghost btn-test-proxy"
            type="button"
            :disabled="tests.proxy === 'running'"
            @click="testTarget('proxy')"
          >
            {{ tests.proxy === 'running' ? '测试中…' : '测试连通性' }}
          </button>
          <span v-if="proxyTest && proxyTest !== 'running'" :class="['test-result', proxyTest.ok ? 'ok' : 'bad']">
            {{ testResult('proxy') }}
          </span>
        </div>
      </div>

      <!-- ── GitHub 加速 ── -->
      <div :class="['tile', { active: store.githubActive }]">
        <div class="tile-head">
          <div class="tile-title">
            <span class="tile-icon">◈</span>
            <div>
              <h3>GitHub 加速</h3>
              <p>用前缀式镜像访问 GitHub，clone / pull 自动改写</p>
            </div>
          </div>
          <label class="switch" :title="store.githubActive ? '关闭加速' : '启用加速'">
            <input
              v-model="settings.github.enabled"
              class="toggle-github"
              type="checkbox"
              aria-label="启用 GitHub 加速"
            />
            <span class="knob" />
          </label>
        </div>

        <div class="fields" :class="{ dim: !store.githubActive }">
          <div class="field">
            <span class="field-label-row">
              <span class="field-label">镜像地址（前缀）</span>
              <button
                class="btn-link"
                type="button"
                :disabled="!store.githubActive || customState('github') === 'running'"
                @click="testCustom('github')"
              >
                {{ customState('github') === 'running' ? '测速中…' : '测自定义' }}
              </button>
              <span
                v-if="customState('github') && customState('github') !== 'running'"
                :class="['inline-test', testClass(customState('github'))]"
                :title="testDetail(customState('github'))"
              >
                {{ testText(customState('github')) }}
              </span>
            </span>
            <input
              v-model="settings.github.mirror"
              class="text-input github-mirror"
              type="text"
              spellcheck="false"
              autocomplete="off"
              :disabled="!store.githubActive"
              :placeholder="effective?.defaults.github_mirror ?? 'https://ghfast.top/'"
            />
            <span class="field-hint">
              最终地址 = 镜像前缀 + 原始仓库地址；系统信息的版本检查也走这里。
            </span>
          </div>

          <div class="preset-block github-presets">
            <div class="preset-head">
              <span class="preset-title">热门镜像 · 点击填入并测速</span>
              <button
                class="btn-link"
                type="button"
                :disabled="!store.githubActive"
                @click="testAllPresets('github')"
              >
                全部测速
              </button>
            </div>
            <div class="preset-list">
              <button
                v-for="p in githubPresetOptions"
                :key="p.url"
                :class="['preset-item', { selected: store.githubActive && settings.github.mirror === p.url }]"
                type="button"
                :disabled="!store.githubActive"
                @click="choosePreset('github', p.url)"
              >
                <span class="preset-name">{{ p.name }}</span>
                <span class="preset-url">{{ p.url || '直连 API' }}</span>
                <span
                  :class="['preset-latency', testClass(presetState('github', p.url))]"
                  :title="testDetail(presetState('github', p.url))"
                >
                  {{ testText(presetState('github', p.url)) }}
                </span>
              </button>
            </div>
          </div>

          <div class="kv-inline">
            <span class="kv-label">当前 origin</span>
            <code class="kv-value" :title="repo?.origin_url">{{ repo?.origin_url || '（仓库尚未就绪）' }}</code>
          </div>
        </div>

        <div class="tile-foot">
          <button
            class="btn-ghost btn-test-github"
            type="button"
            :disabled="tests.github === 'running'"
            @click="testTarget('github')"
          >
            {{ tests.github === 'running' ? '测试中…' : '测试连通性' }}
          </button>
          <span v-if="githubTest && githubTest !== 'running'" :class="['test-result', githubTest.ok ? 'ok' : 'bad']">
            {{ testResult('github') }}
          </span>
        </div>
      </div>

      <!-- ── pip 加速 + 依赖状态 ── -->
      <div :class="['tile', { active: store.pipActive }]">
        <div class="tile-head">
          <div class="tile-title">
            <span class="tile-icon">⬇</span>
            <div>
              <h3>pip 加速</h3>
              <p>安装脚本依赖（torch / easyocr 等）时使用的索引源</p>
            </div>
          </div>
          <label class="switch" :title="store.pipActive ? '关闭加速（走官方 PyPI）' : '启用加速'">
            <input
              v-model="settings.pip.enabled"
              class="toggle-pip"
              type="checkbox"
              aria-label="启用 pip 加速"
            />
            <span class="knob" />
          </label>
        </div>

        <div class="fields" :class="{ dim: !store.pipActive }">
          <div class="field">
            <span class="field-label-row">
              <span class="field-label">镜像源</span>
              <button
                class="btn-link"
                type="button"
                :disabled="!store.pipActive || customState('pip') === 'running'"
                @click="testCustom('pip')"
              >
                {{ customState('pip') === 'running' ? '测速中…' : '测自定义' }}
              </button>
              <span
                v-if="customState('pip') && customState('pip') !== 'running'"
                :class="['inline-test', testClass(customState('pip'))]"
                :title="testDetail(customState('pip'))"
              >
                {{ testText(customState('pip')) }}
              </span>
            </span>
            <input
              v-model="settings.pip.index_url"
              class="text-input pip-index"
              type="text"
              spellcheck="false"
              autocomplete="off"
              :disabled="!store.pipActive"
              :placeholder="effective?.defaults.pip_index_url ?? 'https://pypi.tuna.tsinghua.edu.cn/simple'"
            />
            <span class="field-hint">
              留空 = 跟随镜像内置源（{{ effective?.defaults.pip_index_url }}）；关闭开关则强制走官方 PyPI
            </span>
          </div>

          <div class="preset-block pip-presets">
            <div class="preset-head">
              <span class="preset-title">热门镜像 · 点击填入并测速</span>
              <button
                class="btn-link"
                type="button"
                :disabled="!store.pipActive"
                @click="testAllPresets('pip')"
              >
                全部测速
              </button>
            </div>
            <div class="preset-list">
              <button
                v-for="p in pipPresetOptions"
                :key="p.url"
                :class="['preset-item', { selected: store.pipActive && settings.pip.index_url === p.url }]"
                type="button"
                :disabled="!store.pipActive"
                @click="choosePreset('pip', p.url)"
              >
                <span class="preset-name">{{ p.name }}</span>
                <span class="preset-url">{{ p.url.replace('https://', '') }}</span>
                <span
                  :class="['preset-latency', testClass(presetState('pip', p.url))]"
                  :title="testDetail(presetState('pip', p.url))"
                >
                  {{ testText(presetState('pip', p.url)) }}
                </span>
              </button>
            </div>
            <span class="field-hint">延迟只是当前网络的一次探测，不代表大文件下载速度。</span>
          </div>

          <div class="deps-row">
            <div class="deps-info">
              <span class="kv-label">脚本依赖</span>
              <span :class="['deps-pill', deps?.status ?? 'unknown']">{{ depsLabel }}</span>
              <span class="deps-hint">{{ depsHint }}</span>
            </div>
            <button
              class="btn-ghost btn-deps-install"
              type="button"
              :disabled="store.depsInstalling"
              @click="store.installDeps()"
            >
              {{ store.depsInstalling ? '安装中…' : '立即安装 / 重装' }}
            </button>
          </div>
        </div>

        <div class="tile-foot">
          <button
            class="btn-ghost btn-test-pip"
            type="button"
            :disabled="tests.pip === 'running'"
            @click="testTarget('pip')"
          >
            {{ tests.pip === 'running' ? '测试中…' : '测试镜像源' }}
          </button>
          <span v-if="pipTest && pipTest !== 'running'" :class="['test-result', pipTest.ok ? 'ok' : 'bad']">
            {{ testResult('pip') }}
          </span>
        </div>
      </div>
    </div>

    <div v-if="depsError" class="inline-warning" role="status">{{ depsError }}</div>

    <footer class="card-foot">
      <button class="btn-primary btn-save-network" type="button" :disabled="saving" @click="store.save()">
        {{ saving ? '保存中…' : '保存并应用' }}
      </button>
      <button class="btn-ghost" type="button" :disabled="saving" @click="resetToDefaults">
        填入默认值
      </button>
      <span v-if="saveError" class="inline-error" role="alert">{{ saveError }}</span>
      <span v-else-if="applied.length" class="ok-text applied-note">{{ applied.join('；') }}</span>
    </footer>
  </section>
</template>

<style scoped>
.network-card {
  padding: 22px 24px;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}

.card-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--text-primary);
  margin: 0 0 4px;
}

.card-desc {
  font-size: 12px;
  color: var(--text-muted);
  margin: 0;
  line-height: 1.7;
  max-width: 68ch;
}

.badge-soft {
  padding: 3px 10px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: rgba(148, 163, 184, 0.06);
  color: var(--text-muted);
  font-size: 11px;
  white-space: nowrap;
}

.loading-row {
  padding: 24px;
  text-align: center;
  color: var(--text-muted);
  font-size: 13px;
}

/* 三块配置：宽屏一行三列，窄屏自动堆叠 */
.tiles {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
  gap: 14px;
}

.tile {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 16px 18px;
  border-radius: 12px;
  border: 1px solid var(--border);
  background: rgba(10, 14, 26, 0.35);
  transition: border-color 0.2s, background 0.2s;
}

.tile.active {
  border-color: var(--border-accent);
  background: rgba(0, 240, 255, 0.035);
}

.tile-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.tile-title {
  display: flex;
  gap: 10px;
  min-width: 0;
}

.tile-icon {
  width: 26px;
  height: 26px;
  flex-shrink: 0;
  display: grid;
  place-items: center;
  border-radius: 8px;
  background: var(--accent-dim);
  color: var(--accent);
  font-size: 13px;
}

.tile-title h3 {
  font-size: 13.5px;
  font-weight: 600;
  color: var(--text-primary);
  margin: 0 0 2px;
}

.tile-title p {
  font-size: 11.5px;
  color: var(--text-muted);
  margin: 0;
  line-height: 1.6;
}

/* ── 开关 ── */
.switch {
  position: relative;
  width: 38px;
  height: 21px;
  flex-shrink: 0;
  cursor: pointer;
}

.switch input {
  position: absolute;
  opacity: 0;
  width: 100%;
  height: 100%;
  margin: 0;
  cursor: pointer;
}

.switch .knob {
  position: absolute;
  inset: 0;
  border-radius: 999px;
  background: rgba(148, 163, 184, 0.22);
  border: 1px solid var(--border);
  transition: background 0.2s, border-color 0.2s;
  pointer-events: none;
}

.switch .knob::after {
  content: '';
  position: absolute;
  top: 2px;
  left: 2px;
  width: 15px;
  height: 15px;
  border-radius: 50%;
  background: var(--text-muted);
  transition: transform 0.18s ease, background 0.18s;
}

.switch input:checked + .knob {
  background: var(--accent-dim);
  border-color: var(--border-accent);
}

.switch input:checked + .knob::after {
  transform: translateX(17px);
  background: var(--accent);
}

.switch input:focus-visible + .knob {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.fields {
  display: flex;
  flex-direction: column;
  gap: 12px;
  transition: opacity 0.2s;
}

.fields.dim {
  opacity: 0.45;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.field-label {
  font-size: 11.5px;
  color: var(--text-secondary);
  font-weight: 500;
}

.text-input {
  width: 100%;
  padding: 8px 11px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: rgba(10, 14, 26, 0.6);
  color: var(--text-primary);
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 12px;
  transition: border-color 0.2s, box-shadow 0.2s;
}

.text-input:focus {
  outline: none;
  border-color: var(--accent);
  box-shadow: 0 0 0 3px rgba(0, 240, 255, 0.1);
}

.text-input:disabled {
  cursor: not-allowed;
}

.field-hint {
  font-size: 11px;
  color: var(--text-muted);
  line-height: 1.55;
}

/* ── 预设镜像 / 自定义测速 ── */
.field-label-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.btn-link {
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--accent);
  font-family: inherit;
  font-size: 11px;
  cursor: pointer;
}

.btn-link:hover:not(:disabled) {
  text-decoration: underline;
}

.btn-link:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.btn-link:focus-visible,
.preset-item:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.inline-test {
  font-size: 11px;
}

.inline-test.ok,
.preset-latency.ok {
  color: var(--success);
}

.inline-test.bad,
.preset-latency.bad {
  color: var(--error);
}

.preset-block {
  display: flex;
  flex-direction: column;
  gap: 7px;
  padding-top: 9px;
  border-top: 1px dashed var(--border);
}

.preset-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.preset-title {
  font-size: 11.5px;
  color: var(--text-secondary);
  font-weight: 500;
}

.preset-list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.preset-item {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
  min-width: 0;
  max-width: 100%;
  padding: 6px 9px;
  border-radius: 7px;
  border: 1px solid var(--border);
  background: rgba(10, 14, 26, 0.45);
  color: var(--text-secondary);
  font-family: inherit;
  text-align: left;
  cursor: pointer;
  transition: border-color 0.2s, background 0.2s;
}

.preset-item:hover:not(:disabled) {
  border-color: var(--border-accent);
}

.preset-item.selected {
  border-color: var(--border-accent);
  background: var(--accent-dim);
}

.preset-item:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.preset-name {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-primary);
}

.preset-url {
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 10px;
  color: var(--text-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 100%;
}

.preset-latency {
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 10px;
  color: var(--text-muted);
}

.kv-inline {
  display: flex;
  gap: 8px;
  align-items: baseline;
  min-width: 0;
}

.kv-label {
  font-size: 11.5px;
  color: var(--text-muted);
  flex-shrink: 0;
}

.kv-value {
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 11px;
  color: var(--text-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* ── 依赖状态 ── */
.deps-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  padding-top: 10px;
  border-top: 1px dashed var(--border);
}

.deps-info {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  flex-wrap: wrap;
}

.deps-pill {
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 11px;
  border: 1px solid var(--border);
  color: var(--text-muted);
}

.deps-pill.ready {
  border-color: rgba(16, 185, 129, 0.35);
  background: var(--success-dim);
  color: var(--success);
}

.deps-pill.installing {
  border-color: rgba(59, 130, 246, 0.35);
  background: rgba(59, 130, 246, 0.12);
  color: var(--info);
}

.deps-pill.error {
  border-color: rgba(239, 68, 68, 0.35);
  background: var(--error-dim);
  color: var(--error);
}

.deps-hint {
  font-size: 11px;
  color: var(--text-muted);
}

/* ── 底部 ── */
.tile-foot {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-top: auto;
}

.test-result {
  font-size: 11px;
  line-height: 1.5;
  word-break: break-word;
}

.test-result.ok {
  color: var(--success);
}

.test-result.bad {
  color: var(--error);
}

.card-foot {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  padding-top: 14px;
  border-top: 1px solid var(--border);
}

.btn-primary,
.btn-ghost {
  padding: 8px 18px;
  border-radius: 8px;
  font-family: inherit;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.2s;
}

.btn-primary {
  border: 1px solid var(--accent);
  background: rgba(0, 240, 255, 0.12);
  color: var(--accent);
}

.btn-primary:hover:not(:disabled) {
  background: rgba(0, 240, 255, 0.22);
}

.btn-ghost {
  border: 1px solid var(--border);
  background: transparent;
  color: var(--text-secondary);
}

.btn-ghost:hover:not(:disabled) {
  border-color: var(--border-accent);
  color: var(--accent);
}

.btn-primary:disabled,
.btn-ghost:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.btn-primary:focus-visible,
.btn-ghost:focus-visible,
.text-input:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.ok-text {
  font-size: 12px;
  color: var(--success);
}

.applied-note {
  word-break: break-all;
}

.inline-error {
  font-size: 12px;
  color: var(--error);
}

.inline-warning {
  font-size: 12px;
  color: var(--warning);
  background: var(--warning-dim);
  border: 1px solid rgba(245, 158, 11, 0.25);
  border-radius: 8px;
  padding: 8px 12px;
}
</style>
