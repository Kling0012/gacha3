import { createApp } from 'vue'
import SiteApp from './SiteApp.vue'
import { siteRouter } from './router.ts'
import '../style.css'
import '../styles/events.css'
import '../styles/gacha.css'
import '../styles/people.css'
import '../styles/account.css'
import '../styles/public.css'

createApp(SiteApp).use(siteRouter).mount('#app')
