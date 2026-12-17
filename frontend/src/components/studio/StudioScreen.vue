<script setup lang="ts">
import { computed, ref, watch, onUnmounted } from 'vue'
import { apiFetch, errMessage } from '@/utils/api'
import { nodeAt, type Frame, type NodeInfo } from '@/utils/studio'

const props = defineProps<{
  serial: string
  frame: Frame | null
  debug: boolean
  waiting: boolean
  guard: boolean
}>()
const emit = defineEmits<{
  action: [name: string]
  live: []
  pick: [node: NodeInfo]
  tap: [node: NodeInfo]
}>()
const img = ref<HTMLImageElement>()
const current = ref(-1)
const hover = ref(-1)
const size = ref([1, 1])
const live = ref('')
const error = ref('')
const search = ref('')
const nodes = computed(() => props.frame?.nodes ?? [])
const selected = computed(() => nodes.value[current.value])
const rows = computed(() =>
  nodes.value
    .map((node, i) => ({ node, i }))
    .filter(({ node }) =>
      [node.text, node.desc, node.resource, node.klass].some((v) => v.includes(search.value.trim())),
    ),
)
const target = computed(() => nodes.value[hover.value >= 0 ? hover.value : current.value])
const box = computed(() => {
  if (!target.value) return {}
  const [l, t, r, b] = target.value.bounds
  const [w, h] = size.value
  return {
    left: (l / w) * 100 + '%',
    top: (t / h) * 100 + '%',
    width: ((r - l) / w) * 100 + '%',
    height: ((b - t) / h) * 100 + '%',
  }
})
let timer: ReturnType<typeof setTimeout>
let generation = 0
watch(
  () => [props.serial, props.frame] as const,
  ([serial, frame]) => {
    const id = ++generation
    clearTimeout(timer)
    hover.value = current.value = -1
    live.value = error.value = search.value = ''
    if (!serial || frame) return
    async function refresh() {
      try {
        if (document.visibilityState !== 'hidden') {
          const data = await apiFetch<{ screenshot: string }>(
            '/api/devices/' + encodeURIComponent(serial) + '/screenshot',
          )
          if (id !== generation) return
          live.value = 'data:image/png;base64,' + data.screenshot
          error.value = ''
        }
      } catch (e) {
        if (id === generation) error.value = errMessage(e, '无法获取设备画面')
      } finally {
        if (id === generation) timer = setTimeout(refresh, 1500)
      }
    }
    refresh()
  },
  { immediate: true },
)
onUnmounted(() => {
  generation++
  clearTimeout(timer)
})
function locate(e: MouseEvent) {
  if (!img.value || !props.frame) return -1
  const rect = img.value.getBoundingClientRect()
  return nodeAt(
    nodes.value,
    ((e.clientX - rect.left) * size.value[0]) / rect.width,
    ((e.clientY - rect.top) * size.value[1]) / rect.height,
  )
}
function pick(i: number) {
  if (!nodes.value[i] || props.waiting) return
  current.value = i
  emit('pick', nodes.value[i])
}
function measure() {
  if (img.value) size.value = [img.value.naturalWidth, img.value.naturalHeight]
}
function tapSelected() {
  const n = selected.value
  if (n && window.confirm('在手机上点击「' + (n.text || n.desc || n.resource) + '」？')) emit('tap', n)
}
</script>

<template>
  <section class="pane screen">
    <header>
      <h2>设备画面</h2>
      <span class="sub">{{
        frame ? '已定格 · ' + nodes.length + ' 个控件' : serial ? '实时预览' : '未连接'
      }}</span>
    </header>
    <div class="canvas">
      <div
        v-if="frame || live"
        class="picture"
        :class="{ pickable: frame }"
        @mousemove="hover = locate($event)"
        @mouseleave="hover = -1"
        @click="pick(locate($event))"
      >
        <img
          ref="img"
          :src="frame ? 'data:image/jpeg;base64,' + frame.image : live"
          alt="设备屏幕"
          draggable="false"
          @load="measure"
        />
        <div v-if="target" class="bounds" :style="box"></div>
      </div>
      <div v-else class="placeholder">
        <svg
          viewBox="0 0 72 100"
          width="64"
          fill="none"
          stroke="currentColor"
          stroke-width="2.4"
          stroke-linecap="round"
        >
          <rect x="9" y="3" width="54" height="94" rx="9" />
          <path d="M31 11h10M30 89h12M20 40v-8h8m16 0h8v8M20 57v8h8m16 0h8v-8M17 48h38" />
        </svg>
        <strong>{{ serial ? (error ? '画面不可用' : '正在获取画面…') : '等待 ADB 设备' }}</strong>
        <p v-if="!serial">连接手机并开启 USB 或无线调试</p>
        <router-link v-if="!serial" to="/">前往仪表盘连接 →</router-link>
      </div>
    </div>
    <p v-if="error" class="bad">{{ error }}</p>
    <div v-if="debug" class="actions">
      <button :disabled="waiting" class="accent" @click="emit('action', 'capture')">
        {{ frame ? '重新捕获' : '捕获页面' }}
      </button>
      <button v-if="frame" :disabled="waiting" @click="emit('live')">实时</button>
      <button :disabled="waiting" @click="emit('action', 'back')">返回</button>
      <button :disabled="waiting" @click="emit('action', 'up')">上滑</button>
      <button :disabled="waiting" @click="emit('action', 'down')">下滑</button>
    </div>
    <p v-if="frame && !nodes.length" class="bad">
      本页未暴露可识别控件，请等待页面加载后重新捕获。纯画布暂不支持点选。
    </p>
    <p v-else class="sub">
      {{
        frame
          ? guard
            ? '点选页面标题或弹窗提示，填入页面标识'
            : '点选控件填入规则，不会立即操作手机'
          : debug
            ? '捕获页面后，可点选控件'
            : '进入独占调试后可捕获页面和测试点击'
      }}
    </p>
    <div v-if="target" class="picked">
      {{ target.klass.split('.').pop() }} · {{ target.text || target.desc || target.resource || '无标签'
      }}<br />{{ target.bounds.join(', ') }} · {{ target.clickable ? '可点击' : '普通节点' }}
    </div>
    <button
      v-if="debug && selected"
      :disabled="
        waiting ||
        !serial ||
        selected.package !== 'com.taobao.taobao' ||
        !(selected.text || selected.desc || selected.resource)
      "
      @click="tapSelected"
    >
      点击所选控件
    </button>
    <details v-if="frame">
      <summary>控件树 · {{ nodes.length }}</summary>
      <input v-model="search" placeholder="搜索文字、描述、ID 或类型" aria-label="搜索控件" />
      <div class="tree" @mouseleave="hover = -1">
        <button
          v-for="{ node, i } in rows"
          :key="i"
          :class="{ selected: current === i }"
          :style="{ paddingLeft: 6 + Math.min(node.depth, 12) * 7 + 'px' }"
          @mouseenter="hover = i"
          @focus="hover = i"
          @blur="hover = -1"
          @click="pick(i)"
        >
          {{ node.klass.split('.').pop() }} {{ node.text || node.desc || node.resource }}
        </button>
        <p v-if="!rows.length">无匹配控件</p>
      </div>
    </details>
  </section>
</template>

<style scoped>
.screen {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.canvas {
  background: var(--bg-primary);
  border: 1px solid var(--border);
  border-radius: 10px;
  display: grid;
  place-items: center;
  min-height: clamp(328px, 48vh, 600px);
  overflow: hidden;
}
.picture {
  position: relative;
  max-width: 100%;
}
.picture img {
  max-height: 62vh;
  width: auto;
}
.pickable {
  cursor: crosshair;
}
.placeholder {
  text-align: center;
  color: var(--text-muted);
  font-size: 12px;
  padding: 18px 6px;
}
.placeholder svg {
  margin: 0 auto 18px;
  color: var(--text-muted);
  opacity: 0.65;
}
.placeholder strong {
  font-size: 15px;
  font-weight: 500;
  color: var(--text-secondary);
}
.placeholder p {
  margin: 4px 0 12px;
}
.bounds {
  position: absolute;
  outline: 2px solid #0abfd3;
  background: rgba(0, 199, 212, 0.2);
  pointer-events: none;
}
.picked {
  font-size: 12px;
  color: var(--accent);
  overflow-wrap: anywhere;
}
.tree {
  max-height: 265px;
  overflow: auto;
  margin-top: 6px;
}
.tree button {
  display: block;
  text-align: left;
  font-size: 12px;
  white-space: nowrap;
  min-width: 100%;
  border: 0;
}
summary {
  cursor: pointer;
  color: var(--text-secondary);
  margin-bottom: 6px;
}
</style>
