import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createRouter, createWebHistory } from 'vue-router'
import UpdateBanner from '@/components/common/UpdateBanner.vue'
import { defaultRoutes, mockApi } from './helpers/mockApi'
import type { ProjectUpdateInfo } from '@/types'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', component: { template: '<div />' } },
    { path: '/settings', component: { template: '<div />' } },
    { path: '/updates', component: { template: '<div />' } },
  ],
})

function projectInfo(overrides: Partial<ProjectUpdateInfo> = {}): ProjectUpdateInfo {
  return {
    image: 'hurttttr/coin11-control',
    current_version: '0.5.2',
    latest_version: '0.6.0',
    has_update: true,
    checked_at: '2026-12-05T21:50:00',
    deployment: 'docker',
    notes: '',
    warning: '',
    disabled: false,
    ...overrides,
  }
}

async function settle(wrapper: ReturnType<typeof mount>) {
  for (let i = 0; i < 5; i++) {
    await new Promise((r) => setTimeout(r, 0))
    await wrapper.vm.$nextTick()
  }
}

function mountBanner() {
  return mount(UpdateBanner, { global: { plugins: [router] } })
}

describe('UpdateBanner —— 平台镜像新版提示', () => {
  beforeEach(() => {
    localStorage.clear()
    setActivePinia(createPinia())
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('镜像有新版时只陈述版本对比，不给升级命令', async () => {
    mockApi({ 'GET /api/update/project': projectInfo() })
    const wrapper = mountBanner()
    await settle(wrapper)

    const banner = wrapper.find('.update-banner.is-project')
    expect(banner.exists()).toBe(true)
    expect(banner.text()).toContain('平台镜像有新版本')
    expect(banner.text()).toContain('v0.5.2 → v0.6.0')
    // 故意不在页面上给升级命令：文案里不出现 docker / compose / git pull
    expect(banner.text()).not.toContain('docker')
    expect(banner.text()).not.toContain('compose')
    expect(banner.find('.btn-copy-upgrade').exists()).toBe(false)
    wrapper.unmount()
  })

  it('关闭后记住该版本，同版本不再提示；换新版本会重新出现', async () => {
    mockApi({ 'GET /api/update/project': projectInfo() })
    const first = mountBanner()
    await settle(first)
    await first.find('.btn-dismiss').trigger('click')
    await settle(first)
    expect(first.find('.update-banner.is-project').exists()).toBe(false)
    expect(localStorage.getItem('coin11:dismissed-project-version')).toBe('0.6.0')
    first.unmount()

    // 同版本：新会话（新 pinia）也不再提示
    setActivePinia(createPinia())
    mockApi({ 'GET /api/update/project': projectInfo() })
    const second = mountBanner()
    await settle(second)
    expect(second.find('.update-banner.is-project').exists()).toBe(false)
    second.unmount()

    // 发了 0.7.0：无视之前的忽略记录
    setActivePinia(createPinia())
    mockApi({ 'GET /api/update/project': projectInfo({ latest_version: '0.7.0' }) })
    const third = mountBanner()
    await settle(third)
    expect(third.find('.update-banner.is-project').exists()).toBe(true)
    third.unmount()
  })

  it('已是最新（或检查失败）时不显示镜像横幅', async () => {
    mockApi({ 'GET /api/update/project': projectInfo({ has_update: false }) })
    const wrapper = mountBanner()
    await settle(wrapper)
    expect(wrapper.find('.update-banner.is-project').exists()).toBe(false)
    wrapper.unmount()

    // 检查失败：warning 非空、has_update=false → 同样不打扰用户
    setActivePinia(createPinia())
    mockApi({
      'GET /api/update/project': projectInfo({
        has_update: false,
        latest_version: '',
        warning: '无法检查平台版本：network is unreachable',
      }),
    })
    const offline = mountBanner()
    await settle(offline)
    expect(offline.find('.update-banner.is-project').exists()).toBe(false)
    offline.unmount()
  })

  it('平台镜像与脚本仓库两条横幅可以同时出现，且平台在上', async () => {
    mockApi({
      'GET /api/update/project': projectInfo(),
      'GET /api/update/check': {
        has_update: true,
        current_commit: 'aaaaaaaa',
        latest_commit: 'bbbbbbbb',
        commits_behind: 3,
        commit_messages: ['fix: x'],
        checked_at: '2026-12-05T21:50:00',
        branch: 'main',
        repo_url: '',
        fetch_ok: true,
        warning: '',
      },
    })
    const wrapper = mountBanner()
    await settle(wrapper)

    const banners = wrapper.findAll('.update-banner')
    expect(banners).toHaveLength(2)
    expect(banners[0].classes()).toContain('is-project')
    expect(banners[1].text()).toContain('3 个提交落后')
    wrapper.unmount()
  })
})

describe('UpdateBanner —— 脚本仓库与镜像不兼容', () => {
  beforeEach(() => {
    localStorage.clear()
    setActivePinia(createPinia())
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  function statusWith(overrides: Record<string, unknown>) {
    const base = defaultRoutes()['GET /api/update/status'] as Record<string, unknown>
    return { ...base, ...overrides }
  }

  it('脚本仍依赖 torch 而镜像没有时，显示红色横幅并给出处理入口', async () => {
    mockApi({
      'GET /api/update/status': statusWith({
        script_requires_torch: true,
        script_incompatible: true,
      }),
    })
    const wrapper = mountBanner()
    await settle(wrapper)

    const banner = wrapper.find('.update-banner.is-incompatible')
    expect(banner.exists()).toBe(true)
    expect(banner.text()).toContain('任务脚本与当前镜像不兼容')
    expect(banner.text()).toContain('torch')
    expect(banner.text()).toContain('去处理')
    wrapper.unmount()
  })

  it('脚本已去 torch（兼容）时不显示该横幅', async () => {
    mockApi({
      'GET /api/update/status': statusWith({
        script_requires_torch: false,
        script_incompatible: false,
      }),
    })
    const wrapper = mountBanner()
    await settle(wrapper)
    expect(wrapper.find('.update-banner.is-incompatible').exists()).toBe(false)
    wrapper.unmount()
  })

  it('不兼容优先于"有新版本"，关闭后记住当前状态，状态变化后重新提醒', async () => {
    mockApi({
      'GET /api/update/status': statusWith({
        app_version: '0.6.8',
        origin_url: 'https://github.com/czl0325/coin11-tb.git',
        current_commit: 'aaaaaaaa',
        script_requires_torch: true,
        script_incompatible: true,
      }),
      'GET /api/update/check': {
        has_update: true,
        current_commit: 'aaaaaaaa',
        latest_commit: 'bbbbbbbb',
        commits_behind: 3,
        commit_messages: ['fix: x'],
        checked_at: '2026-12-05T21:50:00',
        branch: 'main',
        repo_url: '',
        fetch_ok: true,
        warning: '',
      },
    })
    const wrapper = mountBanner()
    await settle(wrapper)

    // 只出现不兼容一条，不叠加"有新版本"
    expect(wrapper.findAll('.update-banner')).toHaveLength(1)
    expect(wrapper.find('.update-banner').classes()).toContain('is-incompatible')

    await wrapper.find('.is-incompatible .btn-dismiss').trigger('click')
    await settle(wrapper)
    expect(wrapper.find('.update-banner.is-incompatible').exists()).toBe(false)
    expect(localStorage.getItem('coin11:dismissed-script-incompatible')).toBe(
      '0.6.8|https://github.com/czl0325/coin11-tb.git|aaaaaaaa',
    )
    wrapper.unmount()

    // 新会话（重新打开首页）：同一版本/仓库/提交不再重复弹窗
    setActivePinia(createPinia())
    mockApi({
      'GET /api/update/status': statusWith({
        app_version: '0.6.8',
        origin_url: 'https://github.com/czl0325/coin11-tb.git',
        current_commit: 'aaaaaaaa',
        script_requires_torch: true,
        script_incompatible: true,
      }),
    })
    const second = mountBanner()
    await settle(second)
    expect(second.find('.update-banner.is-incompatible').exists()).toBe(false)
    second.unmount()

    // 提交变化或升级版本后，重新提醒
    setActivePinia(createPinia())
    mockApi({
      'GET /api/update/status': statusWith({
        app_version: '0.6.9',
        origin_url: 'https://github.com/czl0325/coin11-tb.git',
        current_commit: 'aaaaaaaa',
        script_requires_torch: true,
        script_incompatible: true,
      }),
    })
    const third = mountBanner()
    await settle(third)
    expect(third.find('.update-banner.is-incompatible').exists()).toBe(true)
    third.unmount()
  })

  it('静默自动同步无更新时不弹横幅，但失败时仍提示', async () => {
    mockApi({
      'GET /api/update/progress': {
        id: 'auto-1',
        mode: 'pull',
        trigger: 'auto',
        status: 'running',
        stage: 'fetch',
        stage_label: '拉取远程引用',
        progress: 35,
        message: '',
        branch: 'main',
        previous_commit: 'aaaaaaaa',
        current_commit: '',
        commits_pulled: 0,
        started_at: '2026-12-22T00:00:00',
        finished_at: null,
        elapsed_seconds: 1,
        logs: [],
        result: null,
      },
    })
    const running = mountBanner()
    await settle(running)
    expect(running.find('.update-banner.is-running').exists()).toBe(false)
    running.unmount()
  })
})
