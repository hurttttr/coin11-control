import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'

const routes: RouteRecordRaw[] = [
  {
    path: '/',
    name: 'dashboard',
    component: () => import('@/views/DashboardView.vue'),
    meta: { title: '仪表盘', icon: 'dashboard' },
  },
  {
    path: '/device/:id',
    name: 'device-detail',
    component: () => import('@/views/DeviceDetailView.vue'),
    meta: { title: '设备详情', icon: 'device' },
  },
  {
    path: '/tasks',
    name: 'tasks',
    component: () => import('@/views/TaskListView.vue'),
    meta: { title: '任务列表', icon: 'tasks' },
  },
  {
    path: '/studio',
    name: 'studio',
    component: () => import('@/views/StudioView.vue'),
    meta: { title: '脚本工作台', icon: 'studio' },
  },
  {
    path: '/updates',
    name: 'updates',
    component: () => import('@/views/UpdateView.vue'),
    meta: { title: '脚本仓库', icon: 'update' },
  },
  {
    path: '/settings',
    name: 'settings',
    component: () => import('@/views/SettingsView.vue'),
    meta: { title: '设置', icon: 'settings' },
  },
  {
    path: '/:pathMatch(.*)*',
    redirect: '/',
  },
]

const router = createRouter({
  // BASE_URL 由 vite 的 base 决定：默认 '/'（本地/单端口部署行为不变），
  // 部署到 GitHub Pages 的 /<repo>/ 子路径时由构建参数注入，避免路由与资源路径错位。
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
})

export default router
