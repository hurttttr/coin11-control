<script setup lang="ts">
import { computed, onMounted, ref, useId } from 'vue'
import { storeToRefs } from 'pinia'
import { useTaskStore } from '@/stores/tasks'
import { useUpdateStore } from '@/stores/update'
import { useNetworkStore } from '@/stores/network'
import { apiFetch, errMessage } from '@/utils/api'
import ErrorBanner from '@/components/common/ErrorBanner.vue'
import NetworkSettingsPane from '@/components/settings/NetworkSettingsPane.vue'

/*
 * 设置页 = 三块互不相干的全局配置：
 *   1. 网络与加速（代理 / GitHub 加速 / pip 加速）—— 独立组件，改动最频繁
 *   2. 自动任务（设备连上就自动跑哪些脚本）
 *   3. 系统信息（版本 / 部署形态 / 仓库路径）—— 纯只读，从「脚本仓库」页挪来，
 *      那里讲的是仓库版本，放平台自身信息反而冲淡主题
 */

/** 自动任务设置接口返回体 */
interface AutoTasksSettings {
  auto_tasks?: string[]
}

const taskStore = useTaskStore()
const updateStore = useUpdateStore()
const networkStore = useNetworkStore()
const { scripts, error: taskError } = storeToRefs(taskStore)
const { status: repoStatus, projectInfo, projectChecking, projectHasUpdate } = storeToRefs(updateStore)

// 勾选列表的 role="group" 需要一个稳定且唯一的 aria-labelledby 目标
const groupLabelId = useId()

const selectedScripts = ref<Set<string>>(new Set())
const loading = ref(false)
const saving = ref(false)
const saveResult = ref<'success' | 'error' | null>(null)
// 加载 / 保存失败的具体原因（后端 detail），供 ErrorBanner 与页脚提示展示
const loadError = ref<string | null>(null)
const saveError = ref<string | null>(null)

const deploymentLabel = computed(() =>
  repoStatus.value?.deployment === 'docker' ? 'Docker 容器' : '源码运行',
)
/** 系统信息的版本检查跟随「网络与加速」里的 GitHub 加速开关 */
const versionAccelerated = computed(() => networkStore.settings.github.enabled)
const repoStateLabel = computed(() => {
  switch (repoStatus.value?.repo_status) {
    case 'ready':
      return '就绪'
    case 'cloning':
      return '初始化中'
    case 'error':
      return '异常'
    default:
      return '未知'
  }
})

async function loadAutoTasks(): Promise<void> {
  loading.value = true
  loadError.value = null
  await taskStore.fetchScripts()
  try {
    const data = await apiFetch<AutoTasksSettings>('/api/settings/auto-tasks')
    selectedScripts.value = new Set(data?.auto_tasks ?? [])
  } catch (e) {
    loadError.value = errMessage(e, '加载自动任务设置失败')
    console.error('[SettingsView] loadAutoTasks failed:', loadError.value)
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  loadAutoTasks()
  void updateStore.loadStatus()
  // 系统信息里要显示"镜像有没有新版"，顺带拉一次（后端有 TTL 缓存，不会每次都打 registry）
  void updateStore.checkProject()
})

function toggleScript(name: string): void {
  const s = new Set(selectedScripts.value)
  if (s.has(name)) s.delete(name)
  else s.add(name)
  selectedScripts.value = s
}

async function handleSave(): Promise<void> {
  saving.value = true
  saveResult.value = null
  saveError.value = null
  try {
    // 走统一的 apiFetch：非 2xx 会带着后端 detail 抛出，而不是静默变成"保存失败"
    await apiFetch('/api/settings/auto-tasks', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ auto_tasks: Array.from(selectedScripts.value) }),
    })
    saveResult.value = 'success'
    setTimeout(() => { saveResult.value = null }, 2000)
  } catch (e) {
    saveResult.value = 'error'
    saveError.value = errMessage(e, '保存设置失败')
    console.error('[SettingsView] handleSave failed:', saveError.value)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div class="settings-page">
    <div class="page-header">
      <div>
        <h1 class="page-title">设置</h1>
        <p class="page-subtitle">网络代理、下载加速与自动化行为</p>
      </div>
    </div>

    <!-- 页面级错误提示：加载设置失败 / 脚本列表失败 / 保存失败 -->
    <ErrorBanner
      :message="loadError ?? saveError ?? taskError"
      :title="loadError ? '加载设置失败' : saveError ? '保存设置失败' : '获取脚本列表失败'"
      :show-retry="!saveError"
      :retrying="loading"
      @retry="loadAutoTasks"
    />

    <!-- ── 1. 网络与加速 ── -->
    <NetworkSettingsPane />

    <!-- ── 2. 自动任务 ── -->
    <section class="card settings-section">
      <div class="section-header">
        <h2 :id="groupLabelId" class="section-title">设备连接后自动运行</h2>
        <p class="section-desc">设备上线后自动把勾选的脚本入队并开始执行（无需打开任务页）</p>
      </div>

      <div v-if="loading" class="loading-hint">加载中...</div>

      <div v-else-if="scripts.length === 0" class="empty-hint">暂无可用脚本</div>

      <!--
        每行用 <label> 包裹原生 checkbox（与 DevicePickerList 同构）：
        点击整行、Tab 聚焦 + Space、屏幕阅读器三条路径都只经过 checkbox 的 change 事件，
        不会像此前「外层 div @click + 内层 checkbox」那样产生双重 toggle。
      -->
      <div v-else class="script-check-list" role="group" :aria-labelledby="groupLabelId">
        <label
          v-for="script in scripts"
          :key="script.name"
          :class="['script-check-item', { checked: selectedScripts.has(script.name) }]"
        >
          <input
            type="checkbox"
            class="script-checkbox"
            :checked="selectedScripts.has(script.name)"
            @change="toggleScript(script.name)"
          />
          <span class="script-info">
            <span class="script-name">{{ script.name }}</span>
            <span v-if="script.description" class="script-desc">{{ script.description }}</span>
          </span>
        </label>
      </div>

      <div class="section-footer">
        <button
          class="btn-save"
          :disabled="saving"
          @click="handleSave"
        >
          {{ saving ? '保存中...' : '保存设置' }}
        </button>
        <span v-if="saveResult === 'success'" class="save-msg success" role="status">✅ 已保存</span>
        <span v-else-if="saveResult === 'error'" class="save-msg error" role="alert">
          ❌ {{ saveError ?? '保存失败' }}
        </span>
      </div>
    </section>

    <!-- ── 3. 系统信息（只读） ── -->
    <section class="card settings-section">
      <div class="section-header with-tools">
        <div>
          <h2 class="section-title">系统信息</h2>
          <p class="section-desc">
            平台本体（后端 / 前端镜像）不会自更新，升级需重新拉取镜像；版本检查会跟随 GitHub 加速设置（当前：{{ versionAccelerated ? '已启用加速' : '直连' }}）
          </p>
        </div>
        <div class="section-tools">
          <span v-if="projectInfo?.checked_at" class="checked-at">
            上次检查 {{ projectInfo.checked_at.replace('T', ' ').slice(0, 19) }}
          </span>
          <button
            class="btn-ghost"
            type="button"
            :disabled="projectChecking"
            @click="updateStore.checkProject({ force: true })"
          >
            {{ projectChecking ? '检查中…' : '检查镜像更新' }}
          </button>
        </div>
      </div>

      <dl class="kv-list">
        <div class="kv-row">
          <dt>平台版本</dt>
          <dd>
            v{{ repoStatus?.app_version || '—' }}
            <span v-if="projectHasUpdate" class="badge-update">
              有新版 v{{ projectInfo?.latest_version }}
            </span>
            <span v-else-if="projectInfo && !projectInfo.disabled && !projectInfo.warning" class="badge-ok">
              已是最新
            </span>
          </dd>
        </div>
        <div class="kv-row">
          <dt>部署方式</dt>
          <dd>{{ deploymentLabel }}</dd>
        </div>
        <div class="kv-row">
          <dt>仓库状态</dt>
          <dd>
            <span :class="['state-dot', repoStatus?.repo_status || 'unknown']" />
            {{ repoStateLabel }}
          </dd>
        </div>
        <div class="kv-row">
          <dt>仓库路径</dt>
          <dd class="mono ellipsis" :title="repoStatus?.repo_path">{{ repoStatus?.repo_path || '—' }}</dd>
        </div>
        <div v-if="projectInfo?.image" class="kv-row">
          <dt>镜像地址</dt>
          <dd class="mono ellipsis" :title="projectInfo.image">{{ projectInfo.image }}</dd>
        </div>
        <div v-if="projectInfo?.check_url" class="kv-row">
          <dt>版本来源</dt>
          <dd class="mono ellipsis" :title="projectInfo.check_url">
            {{ projectInfo.source === 'github-api' ? 'GitHub API' : '镜像仓库' }} · {{ projectInfo.check_url }}
          </dd>
        </div>
      </dl>

      <!-- 检查失败 / 被关闭：说明原因，但不影响页面其它功能 -->
      <div v-if="projectInfo?.warning" class="inline-warning" role="status">
        {{ projectInfo.warning }}
      </div>

      <div v-if="repoStatus?.deployment === 'docker'" class="docker-tip">
        <span class="tip-title">升级方式</span>
        <p>在部署目录重新拉取镜像并重建容器即可；配置都持久化在 <code>/app/data</code> 卷内，不会丢。</p>
      </div>
    </section>
  </div>
</template>

<style scoped>
.settings-page {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.page-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
}

.page-title {
  font-size: 24px;
  font-weight: 700;
  margin: 0;
  color: var(--text-primary);
}

.page-subtitle {
  font-size: 14px;
  color: var(--text-muted);
  margin: 4px 0 0;
  font-family: inherit;
}

.settings-section {
  padding: 22px 24px;
}

.section-header {
  margin-bottom: 14px;
}

/* 系统信息：标题与"检查更新"按钮同一行 */
.section-header.with-tools {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}

.section-tools {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.checked-at {
  font-size: 11px;
  color: var(--text-muted);
}

.btn-ghost {
  padding: 6px 14px;
  border-radius: 8px;
  border: 1px solid var(--border);
  background: transparent;
  color: var(--text-secondary);
  font-family: inherit;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.2s;
}

.btn-ghost:hover:not(:disabled) {
  border-color: var(--border-accent);
  color: var(--accent);
}

.btn-ghost:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.btn-ghost:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.badge-update {
  margin-left: 8px;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 11px;
  border: 1px solid rgba(139, 92, 246, 0.4);
  background: rgba(139, 92, 246, 0.14);
  color: #a78bfa;
}

.badge-ok {
  margin-left: 8px;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 11px;
  border: 1px solid rgba(16, 185, 129, 0.35);
  background: var(--success-dim);
  color: var(--success);
}

.section-title {
  font-size: 16px;
  font-weight: 600;
  margin: 0 0 6px;
  color: var(--text-primary);
}

.section-desc {
  font-size: 12px;
  color: var(--text-muted);
  margin: 0;
  line-height: 1.7;
}

.loading-hint,
.empty-hint {
  padding: 30px;
  text-align: center;
  color: var(--text-muted);
  font-size: 13px;
}

.script-check-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
  max-height: 400px;
  overflow-y: auto;
}

.script-check-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.15s;
  border: 1px solid transparent;
  /* label 包裹整行，避免拖选时选中文本 */
  user-select: none;
}

.script-check-item:hover {
  background: rgba(0, 240, 255, 0.06);
}

/* ── 键盘焦点可见性：焦点在行内 checkbox 上时高亮整行 ── */
.script-check-item:focus-within {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.btn-save:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.script-check-item.checked {
  background: rgba(0, 240, 255, 0.08);
  border-color: rgba(0, 240, 255, 0.2);
}

.script-checkbox {
  accent-color: var(--accent);
  flex-shrink: 0;
  width: 16px;
  height: 16px;
}

.script-info {
  flex: 1;
  min-width: 0;
}

/* span 替代原 div 后需显式块级化，保持两行竖排的原有视觉 */
.script-name {
  display: block;
  font-size: 13px;
  font-weight: 500;
  color: var(--text-primary);
}

.script-desc {
  display: block;
  font-size: 11px;
  color: var(--text-muted);
  margin-top: 2px;
}

.section-footer {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid var(--border);
}

.btn-save {
  padding: 10px 24px;
  border-radius: 8px;
  border: none;
  background: var(--accent);
  color: #000;
  font-family: inherit;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
}

.btn-save:hover:not(:disabled) {
  opacity: 0.9;
}

.btn-save:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.save-msg {
  font-size: 13px;
  font-weight: 500;
}

.inline-warning {
  margin-top: 12px;
  font-size: 12px;
  color: var(--warning);
  background: var(--warning-dim);
  border: 1px solid rgba(245, 158, 11, 0.25);
  border-radius: 8px;
  padding: 8px 12px;
}

.save-msg.success { color: var(--success); }
.save-msg.error { color: var(--error); }

/* ── 系统信息 ── */
.kv-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.kv-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 16px;
  font-size: 13px;
}

.kv-row dt {
  color: var(--text-muted);
  flex-shrink: 0;
}

.kv-row dd {
  color: var(--text-secondary);
  text-align: right;
  min-width: 0;
}

.mono {
  font-family: 'JetBrains Mono', 'Fira Code', Consolas, monospace;
}

.ellipsis {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  max-width: 100%;
}

.state-dot {
  display: inline-block;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  margin-right: 6px;
  background: var(--text-muted);
}

.state-dot.ready {
  background: var(--success);
  box-shadow: 0 0 8px rgba(16, 185, 129, 0.6);
}

.state-dot.cloning {
  background: var(--info);
}

.state-dot.error {
  background: var(--error);
}

.docker-tip {
  margin-top: 14px;
  border: 1px dashed rgba(59, 130, 246, 0.35);
  border-radius: 10px;
  padding: 12px 14px;
  background: rgba(59, 130, 246, 0.06);
  font-size: 12px;
  color: var(--text-secondary);
  line-height: 1.7;
}

.tip-title {
  display: block;
  color: var(--info);
  font-weight: 600;
  margin-bottom: 4px;
}

.docker-tip p {
  margin: 0 0 6px;
}

.docker-tip code {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 5px;
  background: rgba(0, 0, 0, 0.3);
  color: var(--accent);
  font-family: 'JetBrains Mono', Consolas, monospace;
  font-size: 12px;
}
</style>
