<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import StudioScreen from '@/components/studio/StudioScreen.vue'
import StudioFlow from '@/components/studio/StudioFlow.vue'
import { useStudioDevice } from '@/composables/useStudioDevice'
import { apiFetch } from '@/utils/api'
import {
  scripts,
  kinds,
  blank,
  studioError,
  type Rule,
  type Config,
  type NodeInfo,
  type Kind,
} from '@/utils/studio'

const route = useRoute()
const script = ref(scripts[0])
const { devices, serial, trace, frame, waiting, online, message, error, linkError, debug, act } =
  useStudioDevice(script, String(route.query.device || ''))
const config = ref<Config>()
const current = computed(() => config.value?.versions[0])
const rules = computed(() => current.value?.rules || [])
const draft = ref(blank())
const editing = ref(-1)
const guard = ref(false)
const loading = ref(false)
const version = ref(0)
const history = ref(false)
const clickRule = computed(() => ['popup', 'step'].includes(draft.value.kind))
const valid = computed(() =>
  clickRule.value
    ? draft.value.guard.trim() &&
      (draft.value.text.trim() || draft.value.resource.trim() || draft.value.desc.trim())
    : draft.value.text.trim(),
)
const run = computed(() => trace.value.run)
const log = computed(() => [...(run.value?.log || [])].reverse())
const hints = {
  popup: '识别弹窗标题后点击关闭控件，每次运行最多触发 3 次。',
  step: '首次进入任务列表时，按保存顺序各点击一次。适合领取等留在本页的操作。',
  button: '添加新的按钮文字，沿用原脚本查找任务标题、浏览和返回的逻辑。',
  skip: '任务标题包含此关键词时跳过，原有排除规则继续生效。',
}
function reset(kind: Kind = draft.value.kind) {
  draft.value = blank(kind)
  editing.value = -1
  guard.value = false
}
function edit(i: number) {
  draft.value = { ...rules.value[i] }
  guard.value = false
  editing.value = i
  history.value = false
}
function pick(node: NodeInfo) {
  error.value = message.value = ''
  if (node.package !== 'com.taobao.taobao') {
    error.value = '两个脚本仅支持选择淘宝内的控件'
    return
  }
  const r = draft.value
  if (guard.value) {
    if (!node.text && !node.desc) {
      error.value = '请选择带文字或描述的页面标识'
      return
    }
    r.guard = node.text || node.desc
    guard.value = false
  } else {
    if (!clickRule.value && !node.text) {
      error.value = '请选择带文字的控件'
      return
    }
    r.text = node.text
    if (clickRule.value) {
      r.desc = node.desc
      r.resource = node.resource
      r.klass = node.klass
    }
    if (!r.name) r.name = (node.text || node.desc || node.resource).slice(0, 60)
    if (!r.name) error.value = '此控件缺少定位属性，请从控件树选择其他节点'
  }
}
async function sync(next?: Rule[]) {
  if (loading.value) return
  loading.value = true
  error.value = message.value = ''
  try {
    config.value = await apiFetch<Config>(
      '/api/studio/rules/' + encodeURIComponent(script.value),
      next
        ? {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ rules: next, revision: current.value?.revision }),
          }
        : {},
    )
    version.value = 0
    reset()
    if (next) message.value = '已保存 v' + current.value?.revision + '，下次启动该脚本时在所有设备生效'
  } catch (e) {
    error.value = studioError(e)
  } finally {
    loading.value = false
  }
}
watch(
  script,
  () => {
    config.value = undefined
    reset('popup')
    history.value = false
    sync()
  },
  { immediate: true },
)
function prepared() {
  const r = { ...draft.value }
  if (!r.name.trim()) r.name = (r.text || r.desc || r.resource).slice(0, 60)
  return r
}
function saveDraft() {
  const next = [...rules.value]
  const r = prepared()
  if (editing.value < 0) next.push(r)
  else next[editing.value] = r
  sync(next)
}
function remove(i: number) {
  if (window.confirm('删除规则「' + rules.value[i].name + '」？'))
    sync(rules.value.filter((_, index) => index !== i))
}
function restore() {
  const old = config.value?.versions[version.value]
  if (old && window.confirm('将当前规则恢复为 v' + old.revision + '？此次操作会创建新版本。')) sync(old.rules)
}
function test() {
  if (
    draft.value.kind === 'skip' ||
    window.confirm('将在 ' + serial.value + ' 上实际点击一次「' + prepared().name + '」，请确认手机页面。')
  )
    act('test', prepared())
}
function runAction(stop = false) {
  if (
    window.confirm(
      stop
        ? '确定停止该设备的运行队列？'
        : '在 ' + serial.value + ' 运行 ' + script.value + '？将使用已保存的规则，完整执行原脚本。',
    )
  )
    act(stop ? 'stop' : 'run')
}
</script>

<template>
  <div class="studio">
    <div class="page-header">
      <div>
        <h1 class="page-title">脚本工作台</h1>
        <p class="page-subtitle">查看任务执行路径，捕获手机控件并维护规则</p>
      </div>
      <router-link v-if="online" :to="'/device/' + encodeURIComponent(serial)">设备详情 →</router-link>
    </div>
    <section class="toolbar pane">
      <label
        >脚本<select v-model="script" :disabled="loading || waiting">
          <option v-for="s in scripts" :key="s">{{ s }}</option>
        </select></label
      >
      <label
        >设备<select v-model="serial" :disabled="debug || waiting">
          <option v-if="!online" :value="serial">{{ serial ? serial + ' · 离线' : '暂无在线设备' }}</option>
          <option v-for="d in devices.devices" :key="d.serial" :value="d.serial">
            {{ d.model }} · {{ d.serial }} {{ d.status === 'busy' ? '运行中' : '' }}
          </option>
        </select></label
      >
      <button :disabled="waiting || devices.loading" @click="devices.fetchDevices()">刷新设备</button>
      <div class="actions">
        <button v-if="debug" :disabled="waiting" @click="act('release')">退出调试</button>
        <button v-else :disabled="!online || waiting || trace.busy || trace.locked" @click="act('acquire')">
          {{ trace.locked ? '调试占用中' : '独占调试' }}
        </button>
        <button v-if="trace.busy" class="bad" :disabled="waiting || !online" @click="runAction(true)">
          停止设备队列
        </button>
        <button
          v-else
          class="accent"
          :disabled="!online || waiting || debug || trace.locked || !config || !!config.warning || loading"
          @click="runAction()"
        >
          ▷ 运行脚本
        </button>
      </div>
    </section>
    <p v-if="config?.warning" class="bad" role="alert">{{ config.warning }}</p>
    <div v-if="trace.active && trace.active !== script" class="notice">
      <span>设备正在运行 {{ trace.active }}，下方为 {{ script }} 的流程。</span>
      <button
        v-if="scripts.includes(trace.active)"
        :disabled="loading || waiting"
        @click="script = trace.active"
      >
        切换到运行中的脚本
      </button>
      <router-link v-else :to="'/device/' + encodeURIComponent(serial)">查看设备日志 →</router-link>
    </div>
    <div
      v-if="waiting || error || linkError || devices.error || message || debug"
      class="notice"
      role="status"
    >
      <span v-if="debug" class="badge">独占调试</span>
      <span v-if="waiting">正在处理，请稍候…</span>
      <span v-else-if="error || devices.error || linkError" class="bad">{{
        error || devices.error || linkError
      }}</span>
      <span v-else>{{ message || '自动分配和启动队列已暂停' }}</span>
    </div>
    <div class="workspace">
      <StudioFlow
        :key="serial + script"
        :script="script"
        :run="run"
        :rules="rules"
        :revision="current?.revision"
        @edit="edit"
      />
      <StudioScreen
        :serial="online ? serial : ''"
        :frame="frame"
        :guard="guard"
        :waiting="waiting"
        :debug="debug"
        @action="act"
        @live="frame = null"
        @pick="pick"
        @tap="act('tap', undefined, $event)"
      />
      <section class="pane editor">
        <header>
          <h2>{{ editing < 0 ? '新增规则' : '编辑规则' }}</h2>
          <button v-if="editing >= 0" @click="reset()">取消编辑</button>
          <span v-else class="sub">仅当前脚本</span>
        </header>
        <div class="types">
          <button
            v-for="(name, kind) in kinds"
            :key="kind"
            :aria-pressed="draft.kind === kind"
            @click="reset(kind)"
          >
            {{ name }}
          </button>
        </div>
        <p class="sub">{{ hints[draft.kind] }}</p>
        <form @submit.prevent="saveDraft">
          <label
            >规则名称<input v-model="draft.name" maxlength="60" placeholder="可选，默认使用目标名称"
          /></label>
          <template v-if="clickRule">
            <label
              >{{ draft.kind === 'popup' ? '弹窗标题' : '页面标识' }}
              <span class="field"
                ><input v-model="draft.guard" maxlength="256" placeholder="完整文字或控件描述" />
                <button
                  type="button"
                  :aria-pressed="guard"
                  :disabled="!frame && !guard"
                  @click="guard = !guard"
                >
                  {{ guard ? '取消选取' : '从图选取' }}
                </button></span
              >
            </label>
            <div class="pair">
              <label>目标文字<input v-model="draft.text" maxlength="256" placeholder="如 暂不开启" /></label>
              <label>目标描述<input v-model="draft.desc" maxlength="256" placeholder="如 关闭按钮" /></label>
            </div>
            <label
              >控件 ID<input v-model="draft.resource" maxlength="256" placeholder="可选，点选控件自动填充"
            /></label>
            <label v-if="draft.klass">控件类型<input v-model="draft.klass" maxlength="256" /></label>
            <p class="sub">已填条件需同时匹配。文字、描述、ID 至少填一项。</p>
          </template>
          <label v-else
            >{{ draft.kind === 'skip' ? '跳过关键词' : '按钮完整文字' }}
            <input
              v-model="draft.text"
              maxlength="256"
              :placeholder="draft.kind === 'skip' ? '如 邀请好友' : '如 逛会场'"
            />
          </label>
          <div class="actions">
            <button type="button" :disabled="!debug || waiting || !valid || !online" @click="test">
              {{ draft.kind === 'skip' ? '测试匹配' : '单步点击' }}
            </button>
            <button class="accent" type="submit" :disabled="!current || loading || waiting || !valid">
              {{ editing < 0 ? '添加并保存' : '保存修改' }}
            </button>
          </div>
        </form>
        <div class="saved">
          <header>
            <h2>已保存 · {{ rules.length }}</h2>
            <button v-if="current" @click="history = !history">v{{ current.revision }} · 版本记录</button>
            <button v-else :disabled="loading" @click="sync()">重新加载</button>
          </header>
          <div v-if="history && config" class="versions">
            <select v-model="version" aria-label="选择历史版本">
              <option v-for="(v, i) in config.versions" :key="v.revision" :value="i">
                v{{ v.revision }} · {{ v.saved || '初始状态' }} · {{ v.rules.length }} 条
              </option>
            </select>
            <p class="sub">
              {{ config.versions[version].rules.map((r) => r.name).join('、') || '无自定义规则' }}
            </p>
            <div class="actions">
              <button :disabled="version === 0 || loading" @click="restore">恢复此版本</button>
              <button :disabled="loading" @click="sync()">重新加载</button>
            </div>
          </div>
          <p v-if="!rules.length" class="sub">
            {{ loading ? '正在读取…' : '尚无自定义规则，沿用原脚本流程' }}
          </p>
          <div v-for="(r, i) in rules" :key="i" class="saved-row">
            <button
              :aria-pressed="r.enabled"
              :disabled="loading"
              @click="sync(rules.map((a, j) => (i === j ? { ...a, enabled: !a.enabled } : a)))"
            >
              {{ r.enabled ? '启用' : '停用' }}
            </button>
            <button class="name" @click="edit(i)">{{ kinds[r.kind] }} · {{ r.name }}</button>
            <button :disabled="loading" @click="edit(i)">编辑</button>
            <button :disabled="loading" class="bad" @click="remove(i)">删除</button>
          </div>
        </div>
      </section>
    </div>
    <section class="pane logs">
      <header>
        <h2>执行日志</h2>
        <span class="sub">{{ run ? '最近一次执行 · 最新在前' : script }}</span>
      </header>
      <p v-if="!run" class="sub">
        {{
          trace.busy
            ? '该设备正在执行其他任务，可到设备详情查看。'
            : '运行后显示所选设备和脚本的日志，最多保留最近 60 行。'
        }}
      </p>
      <div v-else class="lines">
        <code
          v-for="(line, i) in log"
          :key="i"
          :class="{ marked: line.startsWith('[流程]') || line.startsWith('[工作台]') }"
          >{{ line }}</code
        >
      </div>
    </section>
  </div>
</template>

<style src="@/assets/styles/studio.css"></style>
