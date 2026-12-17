import { onMounted, onUnmounted, ref } from 'vue'

/** 任务页只订阅队列变更，无需为每台设备启动截图流。 */
export function useTaskEvents(refresh: () => Promise<unknown>) {
  const live = ref(false)
  let socket: WebSocket | undefined
  let retry: ReturnType<typeof setTimeout> | undefined
  let timer: ReturnType<typeof setInterval> | undefined
  let pending: ReturnType<typeof setTimeout> | undefined
  let lastSeen = 0
  let failures = 0
  let disposed = false
  let busy = false
  let dirty = false

  function schedule() {
    dirty = true
    if (pending || busy || disposed || document.hidden) return
    pending = setTimeout(async () => {
      pending = undefined
      busy = true
      dirty = false
      try {
        await refresh()
      } finally {
        busy = false
        if (dirty) schedule()
      }
    }, 200)
  }

  function connect() {
    const token = import.meta.env.VITE_WS_TOKEN
    if (!token || disposed) return
    const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:'
    const ws = new WebSocket(protocol + '//' + location.host + '/ws/tasks?token=' + encodeURIComponent(token))
    socket = ws
    lastSeen = Date.now()
    ws.onmessage = ({ data }) => {
      if (disposed || socket !== ws) return
      live.value = true
      lastSeen = Date.now()
      failures = 0
      if (data === 'changed') schedule()
    }
    ws.onclose = ({ code }) => {
      if (disposed || socket !== ws) return
      live.value = false
      socket = undefined
      if (code !== 4001) retry = setTimeout(connect, Math.min(30000, 1000 * 2 ** failures++))
    }
  }

  onMounted(() => {
    connect()
    document.addEventListener('visibilitychange', schedule)
    timer = setInterval(() => {
      if (socket && Date.now() - lastSeen > 45000) socket.close()
      if (!live.value && !document.hidden) schedule()
    }, 10000)
  })
  onUnmounted(() => {
    disposed = true
    document.removeEventListener('visibilitychange', schedule)
    clearInterval(timer)
    clearTimeout(retry)
    clearTimeout(pending)
    socket?.close()
  })
  return live
}
