import { createApp } from 'vue'
import SiteApp from './SiteApp.vue'
import { siteRouter } from './router.ts'
import '../style.css'

createApp(SiteApp).use(siteRouter).mount('#app')
