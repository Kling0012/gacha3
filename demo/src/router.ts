import { createRouter, createWebHashHistory } from 'vue-router'
import Top from './views/Top.vue'
import Receive from './views/Receive.vue'

export const router = createRouter({
  // デモは静的なファイルで配るのでハッシュ。本物では createWebHistory に替える（パスは同じ）。
  history: createWebHashHistory(),
  routes: [
    { path: '/', component: Top, meta: { title: 'ガチャボックス' } },
    { path: '/signup', component: () => import('./views/Auth.vue'), props: { mode: 'signup' }, meta: { title: 'はじめる' } },
    { path: '/login', component: () => import('./views/Auth.vue'), props: { mode: 'login' }, meta: { title: 'ログイン' } },
    { path: '/local', component: () => import('./views/LocalList.vue'), meta: { title: 'ガチャ' } },
    { path: '/local/g/:id', component: () => import('./views/GachaEdit.vue'), props: true, meta: { title: 'ガチャの中身' } },
    { path: '/local/g/:id/run', component: () => import('./views/GachaRun.vue'), props: true, meta: { title: '回す' } },
    { path: '/dl/:token', component: Receive, props: true, meta: { title: '受け取り' } },
    { path: '/me', component: () => import('./views/MyPrizes.vue'), meta: { title: '自分の景品' } },
    { path: '/:rest(.*)*', redirect: '/' },
  ],
  scrollBehavior: (_to, _from, saved) => saved ?? { top: 0 },
})

router.afterEach((to) => {
  const t = to.meta.title as string | undefined
  document.title = t && t !== 'ガチャボックス' ? `${t} – ガチャボックス` : 'ガチャボックス'
})
