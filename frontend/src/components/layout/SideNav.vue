<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

const light = ref(document.documentElement.dataset.theme === 'light')
function toggleTheme() {
  light.value = !light.value
  const theme = light.value ? 'light' : 'dark'
  document.documentElement.dataset.theme = theme
  try { localStorage.setItem('coin11:theme', theme) } catch { /* 仅本次生效 */ }
}

const route = useRoute()
const router = useRouter()

// 构建时由 vite.config.ts 注入（package.json version）
const appVersion = import.meta.env.VITE_APP_VERSION ?? '0.0.0'

interface NavItem {
  name: string
  path: string
  icon: string
}

const navItems: NavItem[] = [
  { name: '仪表盘', path: '/', icon: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z' },
  { name: '任务列表', path: '/tasks', icon: 'M3 6l2 2 3-4 M11 6h10 M3 16l2 2 3-4 M11 16h10' },
  { name: '脚本工作台', path: '/studio', icon: 'M3 4h7v6H3z M14 14h7v6h-7z M6.5 10v7H14 M14 4h7m-7 4h5' },
  { name: '脚本仓库', path: '/updates', icon: 'M3 5h7l2 3h9v12H3z M10 12l-2 2 2 2 M14 12l2 2-2 2' },
  { name: '设置', path: '/settings', icon: 'M3 7h4m4 0h10M3 17h10m4 0h4 M11 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0 M17 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0' },
]

const isActive = (item: NavItem) => {
  if (item.path === '/') return route.path === '/'
  return route.path.startsWith(item.path)
}

function navigate(item: NavItem): void {
  router.push(item.path)
}
</script>

<template>
  <nav class="side-nav">
    <div class="nav-header">
      <div class="logo">
        <span class="logo-icon">⧫</span>
        <span class="logo-text">Coin11<span class="accent">-TB</span></span>
      </div>
      <div class="logo-subtitle">控制平台</div>
    </div>

    <div class="nav-items">
      <button
        v-for="item in navItems"
        :key="item.path"
        :class="['nav-item', { active: isActive(item) }]"
        :aria-current="isActive(item) ? 'page' : undefined"
        :title="item.name"
        :aria-label="item.name"
        @click="navigate(item)"
      >
        <svg class="nav-icon" aria-hidden="true" width="19" height="19" viewBox="0 0 24 24"
          fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
          <path :d="item.icon" />
        </svg>
        <span class="nav-label">{{ item.name }}</span>
        <span v-if="isActive(item)" class="nav-indicator" />
      </button>
      <button class="nav-item theme-toggle" @click="toggleTheme" :aria-label="light ? '切换到深色' : '切换到浅色'">
        <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">
          <path v-if="light" d="M21 13A9 9 0 0 1 11 3a9 9 0 1 0 10 10Z" />
          <g v-else>
            <circle cx="12" cy="12" r="4" />
            <path d="M12 1v3m0 16v3M1 12h3m16 0h3M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2" />
          </g>
        </svg>
        <span class="nav-label">{{ light ? '深色' : '浅色' }}</span>
      </button>
    </div>

    <div class="nav-footer">
      <div class="version-info">v{{ appVersion }}</div>
    </div>
  </nav>
</template>

<style scoped>
.side-nav {
  width: var(--sidebar-width);
  height: 100vh;
  background: var(--bg-secondary);
  border-right: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  position: fixed;
  left: 0;
  top: 0;
  z-index: 100;
  user-select: none;
}

.nav-header {
  padding: 24px 20px 20px;
  border-bottom: 1px solid var(--border);
}

.logo {
  display: flex;
  align-items: center;
  gap: 10px;
}

.logo-icon {
  font-size: 22px;
  color: var(--accent);
  text-shadow: 0 0 10px var(--accent-glow);
}

.logo-text {
  font-size: 20px;
  font-weight: 700;
  letter-spacing: 0.5px;
  color: var(--text-primary);
}

.accent {
  color: var(--accent);
}

.logo-subtitle {
  font-size: 13px;
  color: var(--text-muted);
  margin-top: 4px;
  margin-left: 32px;
  letter-spacing: 2px;
  text-transform: uppercase;
}

.nav-items {
  flex: 1;
  padding: 12px 10px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.nav-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 16px;
  border-radius: 10px;
  background: transparent;
  border: none;
  color: var(--text-secondary);
  font-family: inherit;
  font-size: 14px;
  cursor: pointer;
  transition: all 0.2s ease;
  position: relative;
  width: 100%;
  text-align: left;
}

.nav-item:hover {
  background: rgba(0, 240, 255, 0.06);
  color: var(--text-primary);
}

.nav-item.active {
  background: var(--accent-dim);
  color: var(--accent);
  box-shadow: inset 0 0 20px rgba(0, 240, 255, 0.05);
}

.nav-icon {
  font-size: 16px;
  width: 24px;
  text-align: center;
  flex-shrink: 0;
}

.nav-label {
  font-weight: 500;
}

.nav-indicator {
  position: absolute;
  right: 10px;
  width: 4px;
  height: 4px;
  border-radius: 2px;
  background: var(--accent);
  box-shadow: 0 0 8px var(--accent-glow);
}

.nav-footer {
  padding: 16px 20px;
  border-top: 1px solid var(--border);
}

.version-info {
  font-size: 11px;
  color: var(--text-muted);
  letter-spacing: 1px;
}

/* ── 中等屏幕：图标模式 ──
   与 global.css 中 --sidebar-width: 76px 的同断点配套。文案全部隐藏后，
   导航的可访问名改由按钮上的 aria-label 提供（display:none 会把文字移出无障碍树），
   鼠标悬停提示则由 title 承担。 */
@media (max-width: 1180px) {
  .logo-text,
  .logo-subtitle,
  .nav-label,
  .nav-indicator {
    display: none;
  }

  .nav-header {
    padding: 20px 0;
    display: flex;
    justify-content: center;
  }

  .logo {
    justify-content: center;
    gap: 0;
  }

  .nav-items {
    padding: 12px 8px;
  }

  .nav-item {
    justify-content: center;
    padding: 12px 0;
  }

  .nav-icon {
    width: auto;
    font-size: 18px;
  }

  .nav-footer {
    padding: 12px 0;
    text-align: center;
  }
}

@media (max-width: 680px) {
  .side-nav {
    width: 100%;
    height: 62px;
    border-bottom: 1px solid var(--border);
    border-right: none;
  }

  .nav-header, .nav-footer { display: none; }
  .nav-items { flex-direction: row; padding: 5px; }
  .nav-item { flex-direction: column; gap: 2px; padding: 3px 0; line-height: 1.4; }
  .nav-label { display: block; font-size: 12px; }
  .nav-item { min-width: 0; }
  .nav-label { white-space: nowrap; }
  .nav-item[aria-label="脚本工作台"] { flex-grow: 1.5; }
}
@media (max-width: 410px) {
  .nav-items { gap: 0; }
  .nav-label { font-size: 10px; }
}

@media (min-width: 681px) {
  .theme-toggle { margin-top: auto; }
}
</style>
