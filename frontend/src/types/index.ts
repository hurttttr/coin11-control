export type DeviceStatus = 'online' | 'offline' | 'busy'
export type TaskStatus = 'pending' | 'running' | 'completed' | 'failed'
export type ConnectionType = 'usb' | 'wifi'

export interface DeviceInfo {
  serial: string
  model: string
  status: DeviceStatus
  connection_type: ConnectionType
  android_version: string
}

export interface TaskInfo {
  id: string
  device_id: string
  script_name: string
  status: TaskStatus
  position: number
  created_at: string
  log: string
}

export interface UpdateInfo {
  has_update: boolean
  current_commit: string
  latest_commit: string
  commits_behind: number
  commit_messages: string[]
  checked_at?: string
  branch?: string
  repo_url?: string
  /** false 表示 fetch 失败，结果是基于本地缓存的远端引用 */
  fetch_ok?: boolean
  warning?: string
}

/** 更新任务状态（后端进程内，刷新页面后可通过 /progress 恢复） */
export type UpdateJobStatus = 'idle' | 'running' | 'success' | 'error'
export type UpdateJobMode = 'pull' | 'reclone' | ''

export interface UpdateJobLog {
  time: string
  level: 'info' | 'warning' | 'error' | 'success' | string
  text: string
}

export interface UpdateJobResult {
  success: boolean
  message: string
  pulled_commits: string[]
  previous_commit?: string
  current_commit?: string
  commits_pulled?: number
  backup_path?: string
}

export interface UpdateJob {
  id: string
  mode: UpdateJobMode
  trigger?: 'manual' | 'auto' | string
  status: UpdateJobStatus
  stage: string
  stage_label: string
  progress: number
  message: string
  branch: string
  previous_commit: string
  current_commit: string
  commits_pulled: number
  started_at: string | null
  finished_at: string | null
  elapsed_seconds: number
  logs: UpdateJobLog[]
  result: UpdateJobResult | null
}

/** 定时自动同步运行状态（嵌套在 GET /api/update/status.auto_sync） */
export interface AutoSyncStatus {
  enabled: boolean
  interval_minutes: number
  running: boolean
  last_run_at: string | null
  next_run_at: string | null
  last_status: 'idle' | 'running' | 'success' | 'skipped' | 'error' | string
  last_message: string
  last_commits_pulled: number
}

/** GET /api/update/status */
export interface UpdateRepoStatus {
  repo_url: string
  origin_url: string
  repo_url_source: 'settings' | 'env' | string
  default_repo_url: string
  recommended_repo_url?: string
  branch: string
  branch_source: 'settings' | 'auto' | string
  repo_path: string
  is_git_repo: boolean
  current_commit: string
  remote_commit: string
  commits_behind: number
  dirty: boolean
  dirty_files: string[]
  deployment: 'docker' | 'source' | string
  app_version: string
  repo_status: string
  repo_error: string
  last_checked_at: string | null
  /** 脚本仓库 utils.py 仍依赖 torch/easyocr（上游旧版） */
  script_requires_torch?: boolean
  /** 脚本要 torch 而当前镜像没有 → 任务会在 import 阶段失败 */
  script_incompatible?: boolean
  /** 定时自动同步状态快照 */
  auto_sync?: AutoSyncStatus
}

/** GET /api/update/settings */
export interface UpdateSettingsInfo {
  repo_url: string
  branch: string
  default_repo_url: string
  effective_repo_url: string
  auto_sync_enabled?: boolean
  auto_sync_interval_minutes?: number
}

export interface UpdateJobStartResponse {
  started: boolean
  reason: string
  job: UpdateJob
}

/** GET /api/update/project —— 平台镜像版本检查 */
export interface ProjectUpdateInfo {
  image: string
  /** 当前运行的版本（app_version） */
  current_version: string
  /** 镜像仓库里最新的 x.y.z 标签；没查到时为空串 */
  latest_version: string
  has_update: boolean
  checked_at: string | null
  deployment: string
  /** GitHub Release 正文（本项目未发 release 时为空） */
  notes: string
  /** 检查失败原因（离线 / 私有镜像 / 无标签），非空时 has_update 一定为 false */
  warning: string
  disabled?: boolean
  /** 本次 tag 来源：github-api（走加速前缀）| registry（回退镜像仓库） */
  source?: string
  /** 本次版本检查实际请求的地址，便于页面核对加速是否生效 */
  check_url?: string
}

export interface UpdateSettingsSaveResponse {
  settings: UpdateSettingsInfo
  previous_repo_url: string
  effective_repo_url: string
  applied: string[]
}

/** ---------- 网络与加速设置（GET/PUT /api/network） ---------- */

export interface ProxySettings {
  enabled: boolean
  /** HTTP 代理，如 http://192.168.1.2:7890 */
  http_proxy: string
  /** HTTPS 代理；留空则复用 HTTP 代理 */
  https_proxy: string
  /** 不走代理的地址（逗号分隔） */
  no_proxy: string
}

export interface GithubAccelSettings {
  enabled: boolean
  /** 前缀式镜像，如 https://ghfast.top/ */
  mirror: string
}

export interface PipAccelSettings {
  enabled: boolean
  /** 留空 = 跟随镜像内 /etc/pip.conf（默认清华源） */
  index_url: string
}

export interface NetworkSettings {
  proxy: ProxySettings
  github: GithubAccelSettings
  pip: PipAccelSettings
}

export interface NetworkEffective {
  proxy_enabled: boolean
  proxy_env: string[]
  pip_index_url: string
  pip_accelerated: boolean
  github_mirror: string
  defaults: {
    github_mirror: string
    pip_index_url: string
    no_proxy: string
  }
}

export interface NetworkRepoInfo {
  /** 页面配置的仓库地址（不含镜像前缀） */
  repo_url: string
  /** 应用镜像前缀后的地址 */
  effective_repo_url: string
  /** origin 实际地址 */
  origin_url: string
}

export interface NetworkPreset {
  name: string
  url: string
}

export interface NetworkVersionCheckInfo {
  enabled: boolean
  /** 系统信息检查版本时实际会请求的 GitHub API 地址 */
  url: string
}

export interface NetworkSettingsInfo {
  settings: NetworkSettings
  effective: NetworkEffective
  repo: NetworkRepoInfo
  /** 后端预设的镜像与索引源；用户仍可输入任意自定义地址 */
  presets: {
    github_mirrors: NetworkPreset[]
    pip_indexes: NetworkPreset[]
  }
  version_check: NetworkVersionCheckInfo
  /** 保存后实际做的变更（例如改写了 origin） */
  applied?: string[]
}

export interface NetworkTestResult {
  ok: boolean
  target: 'github' | 'pip' | string
  url: string
  elapsed_ms: number
  detail: string
}

/** GET /api/deps（任务脚本运行时依赖状态） */
export interface DepsStatus {
  profile: string
  status: 'unknown' | 'disabled' | 'ready' | 'installing' | 'error' | string
  message: string
  auto_install: boolean
  python: string
  deps_root: string
  target_dir: string
  requirements: string[]
  missing: string[]
  installing: boolean
  started_at: string | null
  finished_at: string | null
  log: string[]
}

export interface ScriptInfo {
  name: string
  path: string
  description: string
}

export interface WSMessage {
  type: 'log' | 'screenshot' | 'screencast' | 'status' | 'error' | 'pong'
  device_id: string
  data: string
}

export interface TaskQueueData {
  device_id: string
  tasks: TaskInfo[]
}

/** 批量操作（分配/启动/停止）的结果 */
export interface BatchTaskResult {
  succeeded: number
  failed: number
  errors: { device_id: string; error: string }[]
}
