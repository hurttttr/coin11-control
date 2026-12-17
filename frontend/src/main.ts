import { createApp } from 'vue'
import { createPinia } from 'pinia'
import router from './router'
import App from './App.vue'
import './assets/styles/global.css'

try {
  if (localStorage.getItem('coin11:theme') === 'light') document.documentElement.dataset.theme = 'light'
} catch { /* 默认深色 */ }

const app = createApp(App)

app.use(createPinia())
app.use(router)

app.mount('#app')
