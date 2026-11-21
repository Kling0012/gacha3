<script setup lang="ts">
// Discord の Bot の設定（#113・#116）: Bot の招待と、リスナーの個人チャンネルを新しく作るカテゴリの選択だけ。
import { computed, ref, watch } from 'vue'
import BackLink from '../../components/BackLink.vue'
import Icon from '../../components/Icon.vue'
import LoadError from '../../components/account/LoadError.vue'
import { api, type DiscordChannels, type DiscordState } from '../../api/index.ts'
import { toast } from '../../toast.ts'
import { errText } from '../../components/account/util.ts'

const props = defineProps<{ pid: number }>()
const st = ref<DiscordState | null>(null)
const data = ref<DiscordChannels | null>(null)
const loadErr = ref<unknown>(null)
const chErr = ref('')
const busy = ref(false)
const cats = ref<string[]>([])

async function load() {
  loadErr.value = null; chErr.value = ''
  try {
    st.value = await api.discordState(props.pid)
    data.value = st.value.guild ? await api.discordChannels(props.pid).catch((e) => { chErr.value = errText(e, 'チャンネルを読めませんでした'); return null }) : null
    cats.value = [...(data.value?.category_ids ?? [])]
  } catch (e) { loadErr.value = e }
}
watch(() => props.pid, load, { immediate: true })

// 使う順は画面の上から
const ordered = computed(() => (data.value?.categories ?? []).map((c) => c.id).filter((id) => cats.value.includes(id)))
const dirty = computed(() => !!data.value && ordered.value.join() !== data.value.category_ids.join())

async function save() {
  busy.value = true
  try { await api.saveDiscordSettings(props.pid, { category_ids: ordered.value }); toast('保存しました'); await load() }
  catch (e) { toast(errText(e, '保存できませんでした')) } finally { busy.value = false }
}
async function unlink() {
  if (!confirm('Bot との結び付けを外します。リスナーの送り先も外れます。')) return
  try { await api.discordUnlink(props.pid); await load(); toast('外しました') } catch (e) { toast(errText(e, '外せませんでした')) }
}
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <header class="bar">
      <BackLink :to="`/p/${pid}/settings`" label="プロジェクトの設定へ" />
      <h1>Discord Bot</h1>
    </header>

    <LoadError v-if="loadErr" :error="loadErr" />
    <template v-else-if="st">
      <section class="section stack" aria-labelledby="bot-h">
        <h2 id="bot-h" class="sr-only">Bot</h2>
        <div v-if="!st.enabled" class="empty"><Icon name="lock" /><p>Discord の Bot は準備中です</p></div>
        <template v-else-if="!st.guild">
          <p>特典配布用のサーバーに Bot を招待すると、リスナーを作るときに送り先のチャンネルを付けられます。回した結果と受け取りリンクがそこに届きます。</p>
          <a class="btn primary block" :href="st.invite_url!"><Icon name="external" size="sm" />Bot をサーバーに招待</a>
        </template>
        <template v-else>
          <div class="row">
            <span class="grow col"><span class="title">{{ st.guild.name ?? 'サーバー' }}</span>
              <span v-if="data" class="sub num">チャンネル {{ data.total }} / {{ data.limit }}</span></span>
            <a class="btn quiet" :href="st.invite_url!">招待し直す</a>
            <button class="btn icon quiet" type="button" aria-label="Bot との結び付けを外す" @click="unlink"><Icon name="x" /></button>
          </div>
          <p v-if="data?.missing_permissions?.length" class="err" role="alert"><Icon name="alert" size="sm" />Bot に足りない権限: {{ data.missing_permissions.join('・') }}（招待し直すと直ります）</p>
          <p v-if="chErr" class="err" role="alert"><Icon name="alert" size="sm" />{{ chErr }}</p>
        </template>
      </section>

      <section v-if="data" class="section stack" aria-labelledby="cat-h">
        <h2 id="cat-h">チャンネルを作るカテゴリ</h2>
        <p class="small muted">リスナーを作るときに「新しく作る」を選ぶと、ここで選んだカテゴリにプライベートチャンネルを作ります。上から順に使い、満杯（{{ data.per_category }}）なら次へ。カテゴリは Discord で作ってください。</p>
        <p v-if="data.categories_full" class="err" role="alert"><Icon name="alert" size="sm" />カテゴリがいっぱいです。Discord で新しいカテゴリを作って選んでください</p>
        <fieldset v-if="data.categories.length" class="cats">
          <legend class="sr-only">カテゴリ</legend>
          <label v-for="c in data.categories" :key="c.id" class="check">
            <input v-model="cats" type="checkbox" :value="c.id" />
            <span class="grow">{{ c.name }}</span><span class="num muted" :class="{ full: c.count >= data.per_category }">{{ c.count }} / {{ data.per_category }}</span>
          </label>
        </fieldset>
        <p v-else class="muted">サーバーにカテゴリがありません。Discord で作ってから開き直してください</p>
        <p v-if="ordered.length && !data.category_ids.length" class="small muted">保存したら「招待し直す」で、チャンネルを作る権限を Bot に足してください</p>
        <button class="btn" type="button" :disabled="!dirty || busy" @click="save">保存</button>
      </section>
    </template>
  </main>
</template>

<style scoped>
.cats { border: 0; padding: 0; margin: 0; display: grid; gap: var(--space-1); }
.check { display: flex; gap: var(--space-3); align-items: center; min-height: 44px; }
.check .grow { flex: 1; min-width: 0; }
.col { display: flex; flex-direction: column; min-width: 0; }
.full { color: var(--color-destructive); }
</style>
