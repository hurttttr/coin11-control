import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import type {
  DepsStatus,
  NetworkRepoInfo,
  NetworkSettings,
  NetworkSettingsInfo,
  NetworkTestResult,
} from '@/types'
import { apiFetch, errMessage } from '@/utils/api'

/** 连通性自检的状态：running 用于按钮转圈，结果对象用于展示文案 */
type TestState = NetworkTestResult | 'running' | null

const emptySettings = (): NetworkSettings => ({
  proxy: { enabled: false, http_proxy: '', https_proxy: '', no_proxy: '' },
  github: { enabled: false, mirror: '' },
  pip: { enabled: true, index_url: '' },
})

export const useNetworkStore = defineStore('network', () => {
  // ── 设置 ──
  const settings = ref<NetworkSettings>(emptySettings())
  const effective = ref<NetworkSettingsInfo['effective'] | null>(null)
  const repo = ref<NetworkRepoInfo | null>(null)
  const presets = ref<NetworkSettingsInfo['presets']>({
    github_mirrors: [],
    pip_indexes: [],
  })
  const loading = ref(false)
  const saving = ref(false)
  const error = ref<string | null>(null)
  const saveError = ref<string | null>(null)
  const applied = ref<string[]>([])
  /** 首次加载完成前，页面不渲染表单（避免用户看到默认值后又跳变） */
  const loaded = ref(false)

  // ── 连通性自检 ──
  const tests = ref<Record<string, TestState>>({})

  // ── 脚本依赖状态（pip 加速的最终消费者）──
  const deps = ref<DepsStatus | null>(null)
  const depsLoading = ref(false)
  const depsError = ref<string | null>(null)

  const proxyActive = computed(() => settings.value.proxy.enabled)
  const githubActive = computed(() => settings.value.github.enabled)
  const pipActive = computed(() => settings.value.pip.enabled)

  /** 依赖是否已经能用（镜像内置 或 上次装好了） */
  const depsReady = computed(() => deps.value?.status === 'ready')
  const depsInstalling = computed(() => !!deps.value?.installing)

  async function load(): Promise<void> {
    loading.value = true
    error.value = null
    try {
      const data = await apiFetch<NetworkSettingsInfo>('/api/network')
      settings.value = { ...emptySettings(), ...(data.settings ?? {}) }
      effective.value = data.effective ?? null
      repo.value = data.repo ?? null
      presets.value = data.presets ?? presets.value
      loaded.value = true
    } catch (e) {
      error.value = errMessage(e, '加载网络设置失败')
      console.error('[network store] load failed:', error.value)
    } finally {
      loading.value = false
    }
  }

  async function save(): Promise<boolean> {
    saving.value = true
    saveError.value = null
    applied.value = []
    try {
      const data = await apiFetch<NetworkSettingsInfo>('/api/network', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(settings.value),
      })
      settings.value = { ...emptySettings(), ...(data.settings ?? {}) }
      effective.value = data.effective ?? null
      repo.value = data.repo ?? null
      presets.value = data.presets ?? presets.value
      applied.value = data.applied ?? []
      return true
    } catch (e) {
      saveError.value = errMessage(e, '保存网络设置失败')
      console.error('[network store] save failed:', saveError.value)
      return false
    } finally {
      saving.value = false
    }
  }

  /**
   * 连通性 / 延迟自检。
   * @param target 后端支持的目标（github / pip）
   * @param key    结果存放的键；代理与 GitHub 加速打的都是 GitHub，
   *               但结果要分别展示，所以允许单独指定（默认与 target 相同）
   * @param url    待测候选地址（可选）：github 视为镜像前缀，pip 视为索引 URL。
   *               不传时测当前已保存的设置，保持旧行为。
   */
  async function runTest(
    target: 'github' | 'pip',
    key: string = target,
    url?: string,
  ): Promise<void> {
    tests.value = { ...tests.value, [key]: 'running' }
    const body: Record<string, string> = { target }
    if (url !== undefined) body.url = url
    try {
      const result = await apiFetch<NetworkTestResult>('/api/network/test', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      tests.value = { ...tests.value, [key]: result }
    } catch (e) {
      tests.value = {
        ...tests.value,
        [key]: {
          ok: false,
          target,
          url: '',
          elapsed_ms: 0,
          detail: errMessage(e, '连通性测试失败'),
        },
      }
    }
  }

  async function loadDeps(): Promise<void> {
    depsLoading.value = true
    depsError.value = null
    try {
      deps.value = await apiFetch<DepsStatus>('/api/deps')
    } catch (e) {
      depsError.value = errMessage(e, '读取依赖状态失败')
    } finally {
      depsLoading.value = false
    }
  }

  async function installDeps(): Promise<void> {
    depsError.value = null
    try {
      await apiFetch('/api/deps/install', { method: 'POST' })
      await loadDeps()
    } catch (e) {
      depsError.value = errMessage(e, '启动依赖安装失败')
    }
  }

  return {
    settings,
    effective,
    repo,
    presets,
    loading,
    saving,
    error,
    saveError,
    applied,
    loaded,
    tests,
    deps,
    depsLoading,
    depsError,
    proxyActive,
    githubActive,
    pipActive,
    depsReady,
    depsInstalling,
    load,
    save,
    runTest,
    loadDeps,
    installDeps,
  }
})
