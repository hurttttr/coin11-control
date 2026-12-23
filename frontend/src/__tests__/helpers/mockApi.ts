/**
 * 单测里的 fetch 桩：按「方法 + 路径」路由，而不是靠 mockResolvedValueOnce 的调用顺序。
 *
 * 起因：设置页现在一进来就要打 5 个接口（脚本列表、自动任务、网络设置、依赖状态、
 * 仓库状态），顺序一旦调整，按顺序录制的 mock 就会整体错位，出现
 * "Cannot read properties of undefined (reading 'ok')" 这类与业务无关的失败。
 *
 * 用法：
 *   const { fn, calls } = mockApi({ 'GET /api/scripts': [{ name: 'a.sh' }] })
 *   // 需要模拟后端报错时，值返回 new Error('后端 detail')
 */
import { vi } from 'vitest'
import type { NetworkSettingsInfo } from '@/types'

function jsonResponse(body: unknown, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    headers: { get: () => 'application/json' },
    json: () => Promise.resolve(body),
  }
}

type RouteValue = unknown
type Routes = Record<string, RouteValue>

/** 各页面挂载时必然会打的基础接口，给一份"一切正常"的默认值 */
export function defaultRoutes(): Routes {
  const network: NetworkSettingsInfo = {
    settings: {
      proxy: { enabled: false, http_proxy: '', https_proxy: '', no_proxy: 'localhost' },
      github: { enabled: false, mirror: 'https://ghfast.top/' },
      pip: { enabled: true, index_url: '' },
    },
    effective: {
      proxy_enabled: false,
      proxy_env: [],
      pip_index_url: 'https://pypi.tuna.tsinghua.edu.cn/simple',
      pip_accelerated: true,
      github_mirror: '',
      defaults: {
        github_mirror: 'https://ghfast.top/',
        pip_index_url: 'https://pypi.tuna.tsinghua.edu.cn/simple',
        no_proxy: 'localhost',
      },
    },
    repo: {
      repo_url: 'https://github.com/czl0325/coin11-tb.git',
      effective_repo_url: 'https://github.com/czl0325/coin11-tb.git',
      origin_url: 'https://github.com/czl0325/coin11-tb.git',
    },
    presets: {
      github_mirrors: [
        { name: 'gh-proxy', url: 'https://gh-proxy.com/' },
        { name: 'ghfast.top', url: 'https://ghfast.top/' },
      ],
      pip_indexes: [
        { name: '清华 TUNA', url: 'https://pypi.tuna.tsinghua.edu.cn/simple' },
        { name: '阿里云', url: 'https://mirrors.aliyun.com/pypi/simple/' },
      ],
    },
    version_check: {
      enabled: false,
      url: 'https://api.github.com/repos/hurttttr/coin11-control/tags?per_page=100',
    },
  }
  return {
    'GET /api/scripts': [],
    'GET /api/settings/auto-tasks': { auto_tasks: [] },
    'GET /api/network': network,
    'GET /api/deps': {
      profile: 'coin11-tb',
      status: 'ready',
      message: '已内置',
      auto_install: true,
      python: '/usr/bin/python3',
      deps_root: '/tmp/py-deps',
      target_dir: '/tmp/py-deps/site-packages',
      requirements: [],
      missing: [],
      installing: false,
      started_at: null,
      finished_at: null,
      log: [],
    },
    'GET /api/update/status': {
      repo_url: 'https://github.com/czl0325/coin11-tb.git',
      origin_url: 'https://github.com/czl0325/coin11-tb.git',
      repo_url_source: 'env',
      default_repo_url: 'https://github.com/czl0325/coin11-tb.git',
      branch: 'main',
      branch_source: 'auto',
      repo_path: '/app/data/coin11_tb',
      is_git_repo: true,
      current_commit: 'abcdef1234',
      remote_commit: 'abcdef1234',
      commits_behind: 0,
      dirty: false,
      dirty_files: [],
      deployment: 'docker',
      app_version: '0.0.0-test',
      repo_status: 'ready',
      repo_error: '',
      last_checked_at: null,
      script_requires_torch: false,
      script_incompatible: false,
      recommended_repo_url: 'https://github.com/hurttttr/coin11-tb.git',
      auto_sync: {
        enabled: false,
        interval_minutes: 60,
        running: false,
        last_run_at: null,
        next_run_at: null,
        last_status: 'idle',
        last_message: '',
        last_commits_pulled: 0,
      },
    },
    'GET /api/update/settings': {
      repo_url: '',
      branch: '',
      default_repo_url: 'https://github.com/czl0325/coin11-tb.git',
      effective_repo_url: 'https://github.com/czl0325/coin11-tb.git',
      auto_sync_enabled: false,
      auto_sync_interval_minutes: 60,
    },
    'GET /api/update/progress': {
      id: '',
      mode: '',
      status: 'idle',
      stage: '',
      stage_label: '',
      progress: 0,
      message: '',
      branch: '',
      previous_commit: '',
      current_commit: '',
      commits_pulled: 0,
      started_at: null,
      finished_at: null,
      elapsed_seconds: 0,
      logs: [],
      result: null,
    },
    'GET /api/update/check': {
      has_update: false,
      current_commit: '',
      latest_commit: '',
      commits_behind: 0,
      commit_messages: [],
      checked_at: '',
      branch: '',
      repo_url: '',
      fetch_ok: true,
      warning: '',
    },
    // 平台镜像版本（顶部横幅 + 设置页系统信息）
    'GET /api/update/project': {
      image: 'hurttttr/coin11-control',
      current_version: '0.5.2',
      latest_version: '0.5.2',
      has_update: false,
      checked_at: '2026-01-01T00:00:00',
      deployment: 'docker',
      notes: '',
      warning: '',
      disabled: false,
      source: 'registry',
      check_url: 'https://registry.hub.docker.com/v2/hurttttr/coin11-control/tags/list',
    },
  }
}

export interface MockApiResult {
  fn: ReturnType<typeof vi.fn>
  calls: { url: string; method: string; body?: unknown }[]
  /** 某个路径被调用了几次（便于断言"保存只提交了一次"） */
  countOf: (method: string, url: string) => number
}

export function mockApi(overrides: Routes = {}): MockApiResult {
  const routes = { ...defaultRoutes(), ...overrides }
  const calls: MockApiResult['calls'] = []

  const fn = vi.fn(async (input: unknown, init?: RequestInit) => {
    const url = typeof input === 'string' ? input : String((input as { url?: string })?.url ?? input)
    const method = (init?.method ?? 'GET').toUpperCase()
    const body = init?.body ? JSON.parse(String(init.body)) : undefined
    calls.push({ url, method, body })

    const value = routes[`${method} ${url}`] ?? routes[`${method} ${url.split('?')[0]}`]
    if (value instanceof Error) {
      return jsonResponse({ detail: value.message }, 500)
    }
    if (value === undefined) {
      // 未声明的接口一律 404，让 "少配了一个路由" 立刻暴露出来
      return jsonResponse({ detail: `未声明的接口: ${method} ${url}` }, 404)
    }
    return jsonResponse(value)
  })

  globalThis.fetch = fn as unknown as typeof fetch

  return {
    fn,
    calls,
    countOf: (method, url) => calls.filter((c) => c.method === method && c.url === url).length,
  }
}
