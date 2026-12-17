<script setup lang="ts">
import { ref, watch, onMounted, onUnmounted } from 'vue'
import { storeToRefs } from 'pinia'
import { useRoute } from 'vue-router'
import { useWebSocketStore } from '@/stores/websocket'
import { useDeviceStore } from '@/stores/devices'
import { useTaskStore } from '@/stores/tasks'
import ScreenViewer from '@/components/monitor/ScreenViewer.vue'
import LogViewer from '@/components/monitor/LogViewer.vue'
import TaskQueue from '@/components/task/TaskQueue.vue'
import StatusIndicator from '@/components/common/StatusIndicator.vue'
import ErrorBanner from '@/components/common/ErrorBanner.vue'

const route = useRoute()
const wsStore = useWebSocketStore()
const deviceStore = useDeviceStore()
const taskStore = useTaskStore()

const { error: deviceError } = storeToRefs(deviceStore)
const { error: taskError, loading: taskLoading } = storeToRefs(taskStore)

const deviceId = ref(route.params.id as string)

const device = ref(
  deviceStore.devices.find((d) => d.serial === deviceId.value) ?? null,
)

function loadDevice(id: string): void {
  device.value = deviceStore.devices.find((d) => d.serial === id) ?? null
  // 如果找不到设备信息则刷新
  if (!device.value) {
    deviceStore.fetchDevices().then(() => {
      if (deviceId.value === id) {
        device.value = deviceStore.devices.find((d) => d.serial === id) ?? null
      }
    })
  }
  taskStore.fetchQueue(id)
  taskStore.fetchScripts()
}

onMounted(() => {
  // WebSocket 截图流连接
  wsStore.connect(deviceId.value)
  loadDevice(deviceId.value)
})

// 支持在同一视图内切换设备（如 /device/A → /device/B）
watch(
  () => route.params.id,
  (newId) => {
    if (!newId || newId === deviceId.value) return
    const oldId = deviceId.value
    wsStore.disconnect(oldId)
    deviceId.value = newId as string
    wsStore.connect(deviceId.value)
    loadDevice(deviceId.value)
  },
)

onUnmounted(() => {
  wsStore.disconnect(deviceId.value)
})

/** 重试当前设备的数据加载（设备信息 + 任务队列） */
function retryLoad(): void {
  loadDevice(deviceId.value)
}
</script>

<template>
  <div class="device-detail">
    <!-- Header -->
    <div class="page-header">
      <div class="header-left">
        <router-link to="/" class="back-link">← 返回仪表盘</router-link>
        <div>
          <h1 class="page-title">
            {{ device?.model ?? deviceId }}
            <StatusIndicator
              v-if="device"
              :status="device.status"
              size="sm"
              :show-label="true"
            />
          </h1>
          <p class="page-subtitle">{{ deviceId }}</p>
        </div>
      </div>
      <div class="header-meta" v-if="device">
        <router-link class="meta-tag" :to="{ path: '/studio', query: { device: deviceId } }">脚本工作台 →</router-link>
        <span class="meta-tag">Android {{ device.android_version }}</span>
        <span class="meta-tag">{{ device.connection_type === 'usb' ? 'USB' : 'WiFi' }}</span>
      </div>
    </div>

    <!-- 页面级错误提示：设备信息 / 任务队列拉取失败 -->
    <ErrorBanner
      :message="deviceError ?? taskError"
      :title="deviceError ? '获取设备信息失败' : '获取任务队列失败'"
      show-retry
      :retrying="taskLoading"
      @retry="retryLoad"
    />

    <!-- Main Grid: 左列「任务队列 + 日志」，右列「设备画面」跨两行 -->
    <div class="detail-grid">
      <!-- 左上: 任务队列（主操作区） -->
      <section class="section tasks-section">
        <TaskQueue :device-id="deviceId" />
      </section>

      <!-- 左下: 日志终端（标题沿用组件内自带的「终端日志」，避免重复占一行） -->
      <section class="section log-section">
        <LogViewer :device-id="deviceId" fill />
      </section>

      <!-- 右列: 设备画面（竖屏，跨两行占满整列高度） -->
      <section class="section screen-section">
        <div class="section-header">
          <h2 class="section-title">实时设备画面</h2>
        </div>
        <ScreenViewer :device-id="deviceId" />
      </section>
    </div>
  </div>
</template>

<style scoped>
.device-detail {
  display: flex;
  flex-direction: column;
  gap: var(--gap-page);
  /* 整页填满视口：高度确定后网格才能把剩余空间按行分配（任务区 1fr、日志固定份额）。
     dvh 兼容移动端地址栏收缩；min-height 兜底避免极矮视口把内容压没。 */
  height: calc(100dvh - 2 * var(--content-pad-y));
  min-height: 560px;
}

/* .page-header 见 global.css（本页无差异） */

.header-left {
  display: flex;
  align-items: flex-start;
  gap: 16px;
}

.back-link {
  font-size: 13px;
  color: var(--accent);
  text-decoration: none;
  padding: 4px 0;
  transition: opacity 0.2s;
  white-space: nowrap;
}

.back-link:hover {
  opacity: 0.8;
  text-decoration: underline;
}

/* .page-title 基础样式见 global.css；本页标题内嵌状态指示器，
   需要额外的 flex 布局，故只覆盖布局相关属性。 */
.page-title {
  display: flex;
  align-items: center;
  gap: 10px;
}

/* 设备序列号使用等宽字体。 */
.page-subtitle {
  font-size: 14px;
  font-family: Consolas, monospace;
}

.header-meta {
  display: flex;
  align-items: center;
  gap: 8px;
}

.meta-tag {
  font-size: 11px;
  padding: 4px 10px;
  border-radius: 6px;
  background: rgba(148, 163, 184, 0.08);
  color: var(--text-muted);
}

/* ── Section Header ── */
.section {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

/* 主网格：左列「任务队列 + 日志」上下分，右列「设备画面」跨两行占满整高。
   画面列宽度按视口宽/高双约束取值（竖屏截图约 9:19.5，按高度给宽才不会被黑边吞掉），
   日志行高度随视口缩放（原来写死 500px 上限，小屏上一屏看不全）。
   区域用 grid-template-areas 声明，模板里 DOM 顺序与视觉顺序解耦。 */
.detail-grid {
  flex: 1 1 auto;
  min-height: 0;
  display: grid;
  grid-template-columns: minmax(0, 1fr) clamp(220px, max(20vw, 24vh), 420px);
  grid-template-rows: minmax(0, 1fr) clamp(180px, 30dvh, 400px);
  grid-template-areas:
    'tasks screen'
    'log   screen';
  gap: var(--gap-page);
  align-items: stretch;
}

/* 任务队列：卡片撑满网格行，任务列表在卡片内部滚动，
   不再把整页顶长（小屏上一屏即可看到画面与日志） */
.tasks-section {
  grid-area: tasks;
  min-height: 0;
}

.tasks-section :deep(.task-queue) {
  flex: 1 1 auto;
  min-height: 0;
}

.tasks-section :deep(.task-list) {
  flex: 1 1 auto;
  min-height: 0;
  overflow-y: auto;
}

/* 设备画面：跨两行，画面占满整列高度 */
.screen-section {
  grid-area: screen;
  min-height: 0;
}

.screen-section :deep(.screen-viewer) {
  flex: 1 1 auto;
  min-height: 0;
}

.log-section {
  grid-area: log;
  min-height: 0;
}

/* ── 窄屏（≤900px）：退化为纵向堆叠，整页恢复自然高度滚动 ── */
@media (max-width: 900px) {
  .device-detail {
    height: auto;
    min-height: 0;
  }

  .detail-grid {
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: auto auto auto;
    grid-template-areas:
      'tasks'
      'screen'
      'log';
  }

  .tasks-section {
    min-height: 320px;
    max-height: 60dvh;
  }

  .screen-section :deep(.screen-viewer) {
    flex: 0 0 auto;
    height: min(55dvh, 420px);
    min-height: 300px;
  }

  .log-section {
    height: 45dvh;
    min-height: 220px;
  }
}

.section-title {
  font-size: 16px;
  font-weight: 600;
  margin: 0;
  color: var(--text-secondary);
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

@media (max-width: 680px) {
  .page-header, .header-left { flex-direction: column; gap: 8px; }
  .page-title { flex-wrap: wrap; }
  .header-left { overflow-wrap: anywhere; }
}
</style>
