import { ref, watch, onUnmounted, computed, onMounted } from 'vue'
import { useDeviceStore } from '@/stores/devices'
import { apiFetch, errMessage } from '@/utils/api'
import { studioError, type Rule, type Trace, type Frame, type NodeInfo } from '@/utils/studio'
import type { Ref } from 'vue'

const emptyTrace = (): Trace => ({ run: null, busy: false, locked: false })

export function useStudioDevice(script: Ref<string>, initial: string) {
  const devices = useDeviceStore()
  const serial = ref(initial)
  const token = ref('')
  const trace = ref<Trace>(emptyTrace())
  const frame = ref<Frame | null>(null)
  const message = ref('')
  const error = ref('')
  const linkError = ref('')
  const waiting = ref(false)
  const key = computed(() => encodeURIComponent(serial.value))
  const endpoint = computed(() => '/api/studio/device/' + key.value)
  const params = computed(() => key.value + '?script=' + encodeURIComponent(script.value))
  const debug = computed(() => !!token.value)
  const online = computed(() => devices.devices.some((d) => d.serial === serial.value))
  let disposed = false
  let poll: ReturnType<typeof setInterval>
  let renew: ReturnType<typeof setInterval>
  let counter = 0
  function post(action: string, rule?: Rule, target?: NodeInfo) {
    return apiFetch<Frame & { message: string; token: string }>(endpoint.value, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action, token: token.value, rule, target }),
    })
  }
  function clear() {
    token.value = ''
    frame.value = null
  }
  async function refresh() {
    if (!online.value || disposed) return
    const id = ++counter
    try {
      const data = await apiFetch<Trace>('/api/studio/trace/' + params.value)
      if (id === counter) {
        trace.value = data
        linkError.value = ''
      }
    } catch (e) {
      if (id === counter) linkError.value = errMessage(e, '流程状态更新失败')
    }
  }
  watch([serial, script, online], () => {
    counter++
    if (!online.value) frame.value = null
    trace.value = emptyTrace()
    linkError.value = message.value = error.value = ''
    refresh()
  })
  watch(
    () => devices.devices,
    (list) => {
      if (!serial.value && list.length) serial.value = list[0].serial
    },
    { immediate: true },
  )
  async function act(action: string, rule?: Rule, target?: NodeInfo) {
    if (waiting.value || !serial.value) return
    error.value = ''
    message.value = ''
    waiting.value = true
    try {
      if (action === 'run') {
        await apiFetch('/api/studio/run/' + params.value, { method: 'POST' })
        message.value = '已提交运行，请查看执行流程'
      } else if (action === 'stop') {
        await apiFetch('/api/devices/' + key.value + '/queue/stop', { method: 'POST' })
        message.value = '已停止队列'
      } else {
        const result = await post(action, rule, target)
        if (action === 'acquire') {
          token.value = result.token
          message.value = '已独占设备，队列启动和自动分配暂停'
        } else if (action === 'release') {
          clear()
          message.value = '已退出调试'
        } else {
          if (result.image) frame.value = result
          message.value = result.message
        }
      }
    } catch (e) {
      error.value = studioError(e)
      if (error.value.includes('调试已过期')) clear()
    } finally {
      waiting.value = false
      if (disposed && token.value) void post('release').catch(() => {})
      await refresh()
    }
  }
  onMounted(() => {
    devices.fetchDevices()
    devices.startPolling()
    refresh()
    poll = setInterval(refresh, 1500)
    renew = setInterval(async () => {
      const previous = token.value
      if (!previous) return
      try {
        await post('renew')
      } catch (e) {
        if (previous === token.value) {
          error.value = errMessage(e, '无法续期，请重新调试')
          if (error.value.includes('调试已过期')) clear()
        }
      }
    }, 25000)
  })
  onUnmounted(() => {
    disposed = true
    clearInterval(poll)
    clearInterval(renew)
    devices.stopPolling()
    if (token.value && !waiting.value) void post('release').catch(() => {})
  })
  return { devices, serial, trace, frame, waiting, online, message, error, linkError, debug, act }
}
