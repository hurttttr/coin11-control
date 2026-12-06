import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import SettingsView from '@/views/SettingsView.vue'
import { mockApi, defaultRoutes } from './helpers/mockApi'
import type { NetworkSettingsInfo } from '@/types'

async function settle(wrapper: ReturnType<typeof mount>) {
  for (let i = 0; i < 5; i++) {
    await new Promise((r) => setTimeout(r, 0))
    await wrapper.vm.$nextTick()
  }
}

function networkPayload(): NetworkSettingsInfo {
  const base = defaultRoutes()['GET /api/network'] as NetworkSettingsInfo
  return base
}

describe('NetworkSettingsPane（设置页的网络与加速面板）', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('三个开关与地址都渲染，默认关闭代理与 GitHub 加速', async () => {
    mockApi()
    const wrapper = mount(SettingsView)
    await settle(wrapper)

    expect(wrapper.find('.toggle-proxy').exists()).toBe(true)
    expect(wrapper.find('.toggle-github').exists()).toBe(true)
    expect(wrapper.find('.toggle-pip').exists()).toBe(true)
    expect((wrapper.find('.toggle-proxy').element as HTMLInputElement).checked).toBe(false)
    // pip 默认是开启的（镜像源）
    expect((wrapper.find('.toggle-pip').element as HTMLInputElement).checked).toBe(true)
    // 依赖状态来自 /api/deps
    expect(wrapper.find('.deps-pill').text()).toBe('已就绪')
    wrapper.unmount()
  })

  it('保存时把开关与地址一起提交给 /api/network', async () => {
    const api = mockApi({ 'PUT /api/network': networkPayload() })
    const wrapper = mount(SettingsView)
    await settle(wrapper)

    await wrapper.find('.toggle-github').setValue(true)
    await wrapper.find('.github-mirror').setValue('https://ghproxy.net/')
    await wrapper.find('.toggle-proxy').setValue(true)
    await wrapper.find('.proxy-http').setValue('http://192.168.1.2:7890')
    await wrapper.find('.toggle-pip').setValue(false)

    await wrapper.find('.btn-save-network').trigger('click')
    await settle(wrapper)

    const put = api.calls.find((c) => c.method === 'PUT' && c.url === '/api/network')
    expect(put?.body).toMatchObject({
      github: { enabled: true, mirror: 'https://ghproxy.net/' },
      proxy: { enabled: true, http_proxy: 'http://192.168.1.2:7890' },
      pip: { enabled: false },
    })
    wrapper.unmount()
  })

  it('pip 镜像源测试走 /api/network/test 并展示结果', async () => {
    const api = mockApi({
      'POST /api/network/test': {
        ok: true,
        target: 'pip',
        url: 'https://pypi.tuna.tsinghua.edu.cn/simple',
        elapsed_ms: 123,
        detail: 'HTTP 200',
      },
    })
    const wrapper = mount(SettingsView)
    await settle(wrapper)

    await wrapper.find('.btn-test-pip').trigger('click')
    await settle(wrapper)

    const post = api.calls.find((c) => c.method === 'POST' && c.url === '/api/network/test')
    expect(post?.body).toEqual({ target: 'pip' })
    expect(wrapper.find('.test-result').text()).toContain('✓')
    wrapper.unmount()
  })

  it('pip 预设点击后填入地址、发候选测速请求并显示延迟', async () => {
    const api = mockApi({
      'POST /api/network/test': {
        ok: true,
        target: 'pip',
        url: 'https://mirrors.aliyun.com/pypi/simple/',
        elapsed_ms: 86,
        detail: 'HTTP 200',
      },
    })
    const wrapper = mount(SettingsView)
    await settle(wrapper)

    const aliyun = wrapper.findAll('.pip-presets .preset-item')[1]
    await aliyun.trigger('click')
    await settle(wrapper)

    expect((wrapper.find('.pip-index').element as HTMLInputElement).value).toBe(
      'https://mirrors.aliyun.com/pypi/simple/',
    )
    const post = api.calls.find(
      (c) =>
        c.method === 'POST' &&
        c.url === '/api/network/test' &&
        (c.body as Record<string, string> | undefined)?.url,
    )
    expect(post?.body).toEqual({
      target: 'pip',
      url: 'https://mirrors.aliyun.com/pypi/simple/',
    })
    expect(
      wrapper.findAll('.pip-presets .preset-item')[1].find('.preset-latency').text(),
    ).not.toBe('点击测速')
    wrapper.unmount()
  })

  it('GitHub 预设与自定义输入并存：预设测速走版本检查地址，自定义仍可保存', async () => {
    const api = mockApi({
      'POST /api/network/test': {
        ok: true,
        target: 'github',
        url: 'https://gh-proxy.com/https://api.github.com/repos/hurttttr/coin11-control/tags?per_page=100',
        elapsed_ms: 132,
        detail: 'HTTP 200',
      },
    })
    const wrapper = mount(SettingsView)
    await settle(wrapper)
    await wrapper.find('.toggle-github').setValue(true)

    // 第一个预设是"直连"，第二个才是 gh-proxy
    const proxy = wrapper.findAll('.github-presets .preset-item')[1]
    await proxy.trigger('click')
    await settle(wrapper)

    const post = api.calls.find((c) => {
      const body = c.body as Record<string, string> | undefined
      return c.method === 'POST' && body?.target === 'github' && body?.url
    })
    expect((post?.body as Record<string, string> | undefined)?.url).toBe('https://gh-proxy.com/')
    expect(wrapper.find('.github-mirror').element).toHaveProperty(
      'value',
      'https://gh-proxy.com/',
    )

    // 用户仍可改成自定义地址，保存时原样提交
    await wrapper.find('.github-mirror').setValue('https://my-proxy.example/')
    await wrapper.find('.btn-save-network').trigger('click')
    await settle(wrapper)
    const put = api.calls.find((c) => c.method === 'PUT' && c.url === '/api/network')
    expect(put?.body).toMatchObject({ github: { mirror: 'https://my-proxy.example/' } })
    wrapper.unmount()
  })

  it('保存失败时展示后端 detail', async () => {
    mockApi({ 'PUT /api/network': new Error('启用代理时至少填写 HTTP 或 HTTPS 代理地址') })
    const wrapper = mount(SettingsView)
    await settle(wrapper)

    await wrapper.find('.btn-save-network').trigger('click')
    await settle(wrapper)

    expect(wrapper.find('.inline-error').text()).toContain('启用代理时至少填写')
    wrapper.unmount()
  })
})
