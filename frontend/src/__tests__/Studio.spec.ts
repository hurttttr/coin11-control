import { mount, flushPromises } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import StudioView from '@/views/StudioView.vue'
import StudioFlow from '@/components/studio/StudioFlow.vue'
import { blank, nodeAt, scripts, type NodeInfo, type Run } from '@/utils/studio'

vi.mock('vue-router', () => ({ useRoute: () => ({ query: {} }) }))
afterEach(() => vi.unstubAllGlobals())

const title: NodeInfo = {
  klass: 'android.widget.TextView',
  desc: '',
  text: '提示',
  package: 'com.taobao.taobao',
  resource: '',
  clickable: false,
  enabled: true,
  depth: 1,
  bounds: [0, 0, 100, 100],
}
const close: NodeInfo = { ...title, text: '关闭', depth: 2, bounds: [10, 10, 80, 40] }

it('优先命中最深的带定位属性节点', () => {
  const nodes = [title, close, { ...close, text: '', depth: 3 }]
  expect(nodeAt(nodes, 20, 20)).toBe(1)
  expect(nodeAt(nodes, 10, 40)).toBe(0)
  expect(nodeAt(nodes, 100, 100)).toBe(-1)
})

it('随真实事件回到下一轮并显示版本差异、历史任务名称和失败位置', async () => {
  const run: Run = {
    id: '1',
    started: '2026-12-17T00:00:00',
    status: 'running',
    seconds: 12,
    version: 'v1',
    stages: [{ index: 6, round: 1, at: '2026-12-17T00:02:00', detail: '浏览会场' }],
    log: [],
  }
  const w = mount(StudioFlow, {
    props: { script: scripts[1], run, revision: 2, rules: [{ ...blank(), name: '关闭提醒' }] },
  })
  expect(w.text()).toContain('进入芭芭农场')
  expect(w.text()).toContain('本步已用 12 秒')
  expect(w.text()).toContain('与本次执行不同')
  expect(w.get('.active').text()).toContain('执行任务')
  await w.get('.rule-tag').trigger('click')
  expect(w.emitted('edit')).toEqual([[0]])
  await w.setProps({
    run: {
      ...run,
      status: 'failed',
      stages: [
        ...run.stages,
        { index: 7, round: 1, at: '2026-12-17T00:02:10' },
        { index: 3, round: 2, at: '2026-12-17T00:02:15' },
      ],
    },
  })
  expect(w.get('.active.failed').text()).toContain('检查弹窗')
  expect(w.text()).toContain('第 2 轮')
  await w.get('.history').trigger('click')
  expect(w.get('.records').text()).toContain('浏览会场')
})

it('捕获后点选不会操作手机，保存规则时携带当前版本，卸载时释放独占', async () => {
  const actions: string[] = []
  const saved = vi.fn()
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, opts?: RequestInit) => {
      const body = JSON.parse(String(opts?.body || '{}'))
      if (url === '/api/devices') return Response.json([{ serial: 'dev', model: '测试机', status: 'online' }])
      if (url.includes('/studio/rules/')) {
        if (opts?.method === 'PUT') saved(body)
        return Response.json({ versions: [{ revision: 2, rules: body.rules || [] }], warning: '' })
      }
      if (url.includes('/studio/device/')) {
        actions.push(body.action)
        if (body.action === 'acquire') return Response.json({ token: 'session' })
        expect(body.token).toBe('session')
        return Response.json({ image: 'test', nodes: [title, close] })
      }
      if (url.endsWith('/screenshot')) return Response.json({ screenshot: '' })
      return Response.json({ busy: false, locked: false, run: null })
    }),
  )
  const w = mount(StudioView, { global: { plugins: [createPinia()], stubs: { RouterLink: true } } })
  const click = async (label: string) => {
    const btn = w.findAll('button').find((b) => b.text() === label)
    expect(btn, label).toBeDefined()
    await btn!.trigger('click')
    await flushPromises()
  }
  try {
    await flushPromises()
    await click('独占调试')
    await click('捕获页面')
    await click('从图选取')
    await click('TextView 提示')
    await click('TextView 关闭')
    expect(actions).toEqual(['acquire', 'capture'])
    await w.get('form').trigger('submit')
    await flushPromises()
    expect(saved).toHaveBeenCalledWith({
      revision: 2,
      rules: [
        expect.objectContaining({
          guard: '提示',
          text: '关闭',
          kind: 'popup',
          klass: 'android.widget.TextView',
        }),
      ],
    })
  } finally {
    w.unmount()
  }
  expect(actions.at(-1)).toBe('release')
})
