<script setup lang="ts">
import { computed, ref } from 'vue'
import { apiFetch, errMessage } from '@/utils/api'

interface Run {
  device_id: string
  script_name: string
  finished_at: string
  status: 'completed' | 'failed'
  duration: number
  attempt: number
}

const rows = ref<Run[]>([])
const expanded = ref(false)
const count = ref(10)
const error = ref('')
const loading = ref(false)
const stats = computed(() => {
  const total = rows.value.length
  const successes = rows.value.filter(row => row.status === 'completed').length
  const seconds = rows.value.reduce((sum, row) => sum + row.duration, 0)
  return total ? '成功率 ' + (100 * successes / total).toFixed(1) + '% · 平均耗时 ' + (seconds / total).toFixed(1) + ' 秒' : ''
})

let latest = 0
async function refresh() {
  if (!expanded.value) return
  const id = ++latest
  loading.value = true
  try {
    const result = await apiFetch<Run[]>('/api/tasks/history')
    if (id === latest) {
      rows.value = result
      error.value = ''
    }
  } catch (e) {
    if (id === latest) error.value = errMessage(e, '读取历史失败')
  } finally {
    if (id === latest) loading.value = false
  }
}
function toggle() {
  expanded.value = !expanded.value
  count.value = 10
  refresh()
}
defineExpose({ refresh })
</script>

<template>
  <section class="history card">
    <button class="heading" :aria-expanded="expanded" @click="toggle">
      执行历史 <span>{{ expanded ? '收起 ↑' : '查看成功率与耗时 ↓' }}</span>
    </button>
    <div v-if="expanded">
      <p v-if="error" role="alert">{{ error }} <button @click="refresh">重试</button></p>
      <p v-else-if="!rows.length">{{ loading ? '正在读取…' : '暂无执行记录' }}</p>
      <template v-if="rows.length">
        <strong>最近 {{ rows.length }} 次 · {{ stats }}</strong>
        <p>最多保留 500 次，重试单独计次，手动停止计入失败。</p>
        <div v-for="(run, index) in rows.slice(0, count)" :key="index" class="run">
          <div>{{ run.script_name }} <small>{{ run.device_id }}</small></div>
          <span :class="run.status">{{ run.status === 'completed' ? '成功' : '失败' }} · 第 {{ run.attempt }} 次</span>
          <span>{{ run.duration.toFixed(1) }} 秒</span>
          <time>{{ run.finished_at.slice(0, 19).replace('T', ' ') }}</time>
        </div>
        <button v-if="count < rows.length" class="more" @click="count += 20">显示更多</button>
      </template>
    </div>
  </section>
</template>

<style scoped>
.history { padding: 0 16px; font-size: 13px; }
button { color: var(--accent); cursor: pointer; }
.heading {
  display: flex;
  width: 100%;
  justify-content: space-between;
  align-items: center;
  padding: 14px 0;
  color: var(--text-primary);
  font-size: 16px;
  font-weight: 600;
}
.heading span { font-size: 13px; color: var(--accent); }
p, small, time { color: var(--text-muted); font-size: 12px; }
small { display: block; }
p { margin-bottom: 12px; }
.run {
  display: grid;
  align-items: center;
  grid-template-columns: minmax(0, 1fr) 120px 90px 150px;
  overflow-wrap: anywhere;
  gap: 8px;
  border-top: 1px solid var(--border);
  padding: 10px 0;
}
.completed { color: var(--success); }
.failed, [role="alert"] { color: var(--error); }
.more { padding: 10px 0; }
@media (max-width: 720px) {
  .run { grid-template-columns: minmax(0, 1fr) auto; }
}
</style>
