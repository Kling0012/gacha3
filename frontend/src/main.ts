import { createApp } from 'vue'
import App from './App.vue'
import { router } from './router.ts'
import { initWorkspace } from './store/workspace.ts'
import './style.css'
import './styles/events.css'
import './styles/gacha.css'
import './styles/people.css'
import './styles/account.css'
import './styles/public.css'
import './styles/run.css'

createApp(App).use(router).mount('#app')
void initWorkspace()
