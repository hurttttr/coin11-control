<script setup lang="ts">
import { computed, ref } from 'vue'
import { scripts, stageNames, type Run, type Rule } from '@/utils/studio'

const props = defineProps<{ script: string; run: Run | null; rules: Rule[]; revision?: number }>()
const emit = defineEmits<{ edit: [index: number] }>()
const names = computed(() => stageNames(props.script))
const latest = computed(() => props.run?.stages.at(-1))
const coin = computed(() => props.script === scripts[0])
const tips = computed(() => [
  '选择设备并打开手机淘宝',
  coin.value ? '从首页找到「领淘金币」' : '从首页找到「芭芭农场」',
  coin.value ? '签到后查找「赚更多金币」或「去赚金币」' : '领取肥料后查找「集肥料」',
  '每轮检查，入口和返回时也处理自定义弹窗',
  rulesHere(4).length ? '只在第一轮按顺序点击' : '可选 · 首轮可增加点击操作',
  coin.value ? '领取奖励，筛选可做任务，排除跳过词' : '检查签到，筛选可做任务，排除跳过词',
  '点击任务按钮，按原脚本浏览或等待',
  '核对列表，必要时重新进入活动',
  '累计两次未找到可执行项后退出循环',
])
const labels = { running: '运行中', failed: '已中断', completed: '已完成' }
const visited = computed(() => new Set(props.run?.stages.map((s) => s.index)))
const history = ref(false)
function rulesHere(i: number) {
  return props.rules
    .map((r, index) => ({ r, index }))
    .filter(({ r }) => r.enabled && (r.kind === 'popup' ? 3 : r.kind === 'step' ? 4 : 5) === i)
}
</script>
<template>
  <section class="pane flow">
    <header>
      <h2>执行流程</h2>
      <span class="badge" :class="{ bad: run?.status === 'failed' }">{{
        run ? labels[run.status] : '流程预览'
      }}</span>
    </header>
    <div class="live" v-if="run" aria-live="polite">
      {{ run.started.slice(11, 19) }} 启动 ·
      {{
        latest ? (latest.round ? '第 ' + latest.round + ' 轮 · ' : '') + names[latest.index] : '尚未收到步骤'
      }}
      <p v-if="latest?.detail">{{ latest.detail }}</p>
      <p class="sub" v-if="run.version || latest">
        {{ run.version ? '执行版本 ' + run.version : '' }}
        {{ latest && run.status === 'running' ? ' · 本步已用 ' + (run.seconds ?? 0) + ' 秒' : '' }}
      </p>
      <p v-if="run.version && revision != null && run.version !== 'v' + revision" class="sub">
        下方规则为当前配置 v{{ revision }}，与本次执行不同
      </p>
    </div>
    <ol>
      <li
        v-for="(name, i) in names"
        :key="name"
        :class="{ seen: visited.has(i), active: latest?.index === i, failed: run?.status === 'failed' }"
      >
        <div class="dot">{{ visited.has(i) && latest?.index !== i ? '✓' : i + 1 }}</div>
        <div>
          <strong>{{ name }}</strong>
          <span v-if="latest?.index === i" class="now">{{
            run?.status === 'running' ? '当前' : '最后到达'
          }}</span>
          <p class="sub">{{ tips[i] }}</p>
          <button
            v-for="{ r, index } in rulesHere(i)"
            :key="index"
            class="rule-tag"
            @click="emit('edit', index)"
          >
            {{ r.name }}
          </button>
          <p v-if="i === 7" class="again">↰ 回到「检查弹窗」继续下一轮</p>
        </div>
      </li>
    </ol>
    <button v-if="run?.stages.length" class="history" @click="history = !history">
      {{ history ? '收起' : '查看' }}实际执行轨迹 · {{ run.stages.length }}
    </button>
    <ol v-if="history && run" class="records">
      <li v-for="(s, i) in run.stages.slice().reverse()" :key="i">
        <code>{{ s.at.slice(11, 19) }}</code> {{ s.round ? '第 ' + s.round + ' 轮' : '准备' }} ·
        {{ names[s.index] }} {{ s.detail }}
      </li>
    </ol>
  </section>
</template>
<style scoped>
.flow ol:not(.records) {
  margin-top: 14px;
}
.flow ol:not(.records) li {
  display: flex;
  align-items: flex-start;
  gap: 11px;
  position: relative;
  padding: 6px 6px 10px;
}
.flow ol:not(.records) li:not(:last-child)::before {
  position: absolute;
  content: '';
  top: 32px;
  left: 18px;
  bottom: -6px;
  width: 1px;
  background: var(--border);
}
.dot {
  width: 25px;
  height: 25px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  flex: none;
  font-size: 12px;
  background: var(--bg-primary);
  color: var(--text-secondary);
  border: 1px solid var(--border);
}
.seen .dot {
  color: var(--success);
  background: var(--success-dim);
}
.active {
  background: var(--accent-dim);
  border-radius: 9px;
}
.active .dot {
  color: var(--bg-primary);
  background: var(--accent);
}
.active.failed .dot {
  background: var(--error);
}
.live,
.now,
.again {
  font-size: 12px;
  color: var(--accent);
  margin-top: 6px;
}
.now {
  margin-left: 10px;
}
strong {
  font-size: 14px;
  font-weight: 600;
}
.flow .rule-tag {
  margin: 4px 5px 0 0;
  padding: 1px 6px;
  font-size: 12px;
  color: var(--accent);
  background: var(--accent-dim);
  overflow-wrap: anywhere;
}
.history {
  margin-top: 8px;
  width: 100%;
}
.live,
.records,
.flow li > div {
  overflow-wrap: anywhere;
  min-width: 0;
}
.records {
  max-height: 190px;
  overflow: auto;
  font-size: 12px;
  color: var(--text-secondary);
  margin-top: 10px;
}
.records code {
  margin-right: 10px;
  color: var(--text-muted);
}
</style>
