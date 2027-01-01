<script setup lang="ts">
// 受け取りページの案内（mock の rcvBoxCard）。ログイン中＝自分の景品に追加、ログインなし＝アカウント作成・ログインへ。
// 置き場は PC の左の列と、狭い画面の景品の後ろの 2 か所（id が重ならないよう sfx を付ける）
import { useRoute } from 'vue-router'
import Icon from './Icon.vue'
import { registrationOpen, user } from '../store/session.ts'

// device はこの端末に記録のある受け取りリンクの数。2 つ以上で一覧への入口を出す（#388）
defineProps<{ sfx: string; added: boolean; device: number; busy?: boolean }>()
defineEmits<{ add: [] }>()
const route = useRoute()
</script>

<template>
  <section v-if="user" class="card card-b rcv-box" :aria-labelledby="`rbx-h${sfx}`">
    <h2 :id="`rbx-h${sfx}`" class="row-title"><Icon name="box" size="sm" />自分の景品に追加</h2>
    <template v-if="added">
      <p class="small okline"><Icon name="check" size="sm" />この景品は自分の景品に入っています。</p>
      <RouterLink class="btn block" to="/me"><Icon name="box" size="sm" />自分の景品を開く</RouterLink>
    </template>
    <template v-else>
      <p class="small muted">このイベントの景品を、自分の景品の一覧にまとめます。新しく当たった景品も自動で増えます。</p>
      <button class="btn primary block" type="button" :disabled="busy" :aria-busy="busy" @click="$emit('add')"><Icon name="plus" size="sm" />{{ busy ? '追加中…' : '自分の景品に追加' }}</button>
      <RouterLink v-if="device >= 2" class="btn block" to="/me"><Icon name="box" size="sm" />自分の景品を開く</RouterLink>
    </template>
  </section>
  <section v-else class="card card-b rcv-box" :aria-labelledby="`rbx-h${sfx}`">
    <RouterLink v-if="device >= 2" class="btn block" to="/me"><Icon name="list" size="sm" />この端末の景品一覧</RouterLink>
    <h2 :id="`rbx-h${sfx}`" class="row-title"><Icon name="box" size="sm" />ログインしてまとめて管理</h2>
    <ul class="rbx-pts small">
      <li><Icon name="check" size="sm" /><span>配信者・イベントをまたいで 1 つの一覧に</span></li>
      <li><Icon name="check" size="sm" /><span>新しく当たると自動で追加</span></li>
      <li><Icon name="check" size="sm" /><span>どの端末でも同じ一覧</span></li>
    </ul>
    <RouterLink v-if="registrationOpen" class="btn primary block" :to="{ path: '/signup', query: { next: route.fullPath } }"><Icon name="plus" size="sm" />アカウント作成</RouterLink>
    <RouterLink class="btn block" :to="{ path: '/login', query: { next: route.fullPath } }">ログイン</RouterLink>
    <p class="xs muted">ログインしなくても、このリンクはこれまでどおり使えます。</p>
  </section>
</template>
