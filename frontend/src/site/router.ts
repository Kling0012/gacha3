import { createRouter, createWebHistory } from 'vue-router'
import Top from '../views/Top.vue'

// 見せる用の版の道は / と /guide だけ。ほかはホームへ戻す（アプリの画面は載せない）
export const siteRouter = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', component: Top, meta: { title: 'ガチャボックス' } },
    { path: '/guide', component: () => import('../views/Guide.vue'), meta: { title: '使い方ガイド' } },
    { path: '/:rest(.*)*', redirect: '/' },
  ],
  scrollBehavior: (_to, _from, saved) => saved ?? { top: 0 },
})

siteRouter.afterEach((to) => {
  const t = to.meta.title as string | undefined
  document.title = t && t !== 'ガチャボックス' ? `${t} – ガチャボックス` : 'ガチャボックス'
})
