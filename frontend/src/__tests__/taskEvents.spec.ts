import { mount } from '@vue/test-utils'
import { defineComponent } from 'vue'
import { afterEach, expect, it, vi } from 'vitest'
import { useTaskEvents } from '@/composables/useTaskEvents'

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
})

it('合并队列通知，失联后轮询，离开页面停止刷新', async () => {
  vi.useFakeTimers()
  vi.stubEnv('VITE_WS_TOKEN', 'test')
  const sockets: FakeSocket[] = []
  class FakeSocket {
    constructor() { sockets.push(this) }
    onmessage!: (event: { data: string }) => void
    onclose!: (event: { code: number }) => void
    close() { this.onclose({ code: 1000 }) }
  }
  vi.stubGlobal('WebSocket', FakeSocket)
  const refresh = vi.fn(async () => {})
  const wrapper = mount(defineComponent({
    setup: () => ({ live: useTaskEvents(refresh) }),
    template: '<div>{{ live }}</div>',
  }))
  const socket = sockets[0]!
  for (let i = 0; i < 100; i++) socket.onmessage({ data: 'changed' })
  await vi.advanceTimersByTimeAsync(300)
  expect(wrapper.text()).toBe('true')
  expect(refresh).toHaveBeenCalledTimes(1)
  socket.close()
  await vi.advanceTimersByTimeAsync(10000)
  expect(wrapper.text()).toBe('false')
  expect(refresh).toHaveBeenCalledTimes(2)
  wrapper.unmount()
  await vi.advanceTimersByTimeAsync(60000)
  expect(refresh).toHaveBeenCalledTimes(2)
})
