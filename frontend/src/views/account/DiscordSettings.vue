<script setup lang="ts">
// Discord のページ（配信者全体、/discord）。2026-11-22 利用者「Discord 用のダッシュボード、設定画面ないよね」→「複数」「OK」。
// サーバー（複数をつなぐ・外す・カテゴリ）／送り先（メンバーごとの送り先と届いたか、付け替え・テスト）／送る内容。
// Bot の無いサイトでは準備中とだけ出す。チャンネルを作る・消すのはここでは持たない（作るのはメンバーを作る場面）。
import { computed, onMounted, ref } from 'vue'
import Icon from '../../components/Icon.vue'
import LoadError from '../../components/account/LoadError.vue'
import DiscordPick from '../../components/account/DiscordPick.vue'
import { api, type DiscordChannels, type DiscordForTarget, type DiscordMember, type DiscordState } from '../../api/index.ts'
import { toast } from '../../toast.ts'
import { errText, timeText } from '../../components/account/util.ts'
import { counts, filterMembers, memberState, type MemberFilter } from '../../domain/discordMembers.ts'

const st = ref<DiscordState | null>(null)
const loadErr = ref<unknown>(null)
const members = ref<DiscordMember[] | null>(null)
const memErr = ref('')

async function load() {
  loadErr.value = null
  try {
    st.value = await api.discordState()
    if (st.value.enabled && st.value.guilds?.length) await loadMembers()
    else members.value = null
  } catch (e) { loadErr.value = e }
}
async function loadMembers() {
  memErr.value = ''
  try { members.value = await api.discordMembers() } catch (e) { memErr.value = errText(e, '一覧を読めませんでした') }
}
onMounted(load)
const guilds = computed(() => st.value?.guilds ?? [])

// ---- サーバーごとのカテゴリ（開いた 1 つだけ読む）
const openG = ref<string | null>(null)
const chData = ref<DiscordChannels | null>(null)
const chErr = ref('')
const cats = ref<string[]>([])
const busy = ref(false)
async function toggleG(id: string) {
  if (openG.value === id) { openG.value = null; return }
  openG.value = id; chData.value = null; chErr.value = ''
  try { chData.value = await api.discordChannels(id); cats.value = [...chData.value.category_ids] } catch (e) { chErr.value = errText(e, 'チャンネルを読めませんでした') }
}
const ordered = computed(() => (chData.value?.categories ?? []).map((c) => c.id).filter((id) => cats.value.includes(id)))
const dirty = computed(() => !!chData.value && ordered.value.join() !== chData.value.category_ids.join())
async function saveCats() {
  if (!openG.value) return
  busy.value = true
  try { await api.saveDiscordSettings({ guild_id: openG.value, category_ids: ordered.value }); toast('保存しました'); chData.value!.category_ids = [...ordered.value]; st.value = await api.discordState() }
  catch (e) { toast(errText(e, '保存できませんでした')) } finally { busy.value = false }
}
async function unlink(id: string, name: string | null) {
  if (!confirm(`「${name || id}」との結び付けを外します。このサーバーに送っていたメンバーの送り先も外れます。Discord のチャンネルは消しません`)) return
  try { await api.discordUnlinkGuild(id); if (openG.value === id) openG.value = null; await load(); toast('外しました') } catch (e) { toast(errText(e, '外せませんでした')) }
}

// ---- 送り先
const filter = ref<MemberFilter>('all')
const q = ref('')
const shown = computed(() => filterMembers(members.value ?? [], filter.value, q.value))
const n = computed(() => counts(members.value ?? []))
const editId = ref<number | null>(null)
const pick = ref<DiscordForTarget | null>(null)
function edit(m: DiscordMember) { editId.value = editId.value === m.id ? null : m.id }
async function saveEdit(m: DiscordMember) {
  if (pick.value && 'channel_id' in pick.value && !pick.value.channel_id) { toast('チャンネルを選んでください'); return }
  busy.value = true
  try { await api.setMemberChannel(m.id, pick.value); editId.value = null; toast(pick.value ? '送り先を変えました' : '送り先を外しました'); await loadMembers() }
  catch (e) { toast(errText(e, '変えられませんでした')) } finally { busy.value = false }
}
async function test(m: DiscordMember) {
  busy.value = true
  try { const r = await api.testMember(m.id); toast(r.ok ? `${m.name} さんのチャンネルに送りました` : `送れませんでした: ${r.error}`); await loadMembers() }
  catch (e) { toast(errText(e, '送れませんでした')) } finally { busy.value = false }
}
const stateText: Record<string, string> = { ok: '届いています', failed: '届いていません', none: '送り先なし', unsent: 'まだ送っていません' }

// ---- 送る内容
async function setLink(e: Event) {
  const v = (e.target as HTMLInputElement).checked
  try { await api.saveDiscordPrefs({ send_link: v }); if (st.value) st.value.send_link = v; toast('保存しました') } catch (err) { toast(errText(err, '保存できませんでした')) }
}
</script>

<template>
  <main id="main" class="page wide has-nav" tabindex="-1">
    <header class="bar">
      <h1>Discord</h1>
    </header>

    <LoadError v-if="loadErr" :error="loadErr" />
    <template v-else-if="st">
      <div v-if="!st.enabled" class="empty"><Icon name="lock" /><p>準備中です</p></div>
      <template v-else>
        <section class="section stack" aria-labelledby="sv-h">
          <div class="head">
            <h2 id="sv-h">サーバー</h2>
            <p v-if="st.bot" class="botst small" :class="{ ok: st.bot.online }" role="status"><span class="dot" aria-hidden="true" />{{ st.bot.online ? `${st.bot.user ?? 'Bot'} が接続中` : 'Bot が止まっています' }}</p>
          </div>
          <p v-if="!guilds.length">特典配布用のサーバーに Bot を招待すると、メンバーを作るときに送り先のチャンネルを付けられます。回した結果と受け取りリンクがそこに届きます。</p>
          <ul v-else class="list">
            <li v-for="g in guilds" :key="g.id">
              <div class="item">
                <span class="grow"><span class="title">{{ g.name || g.id }}</span>
                  <span class="sub">{{ g.category_ids.length ? `チャンネルを作るカテゴリ ${g.category_ids.length}` : 'チャンネルを作るカテゴリなし' }}</span></span>
                <button class="btn quiet" type="button" :aria-expanded="openG === g.id" :aria-controls="`g-${g.id}`" @click="toggleG(g.id)">カテゴリ</button>
                <button class="btn icon quiet" type="button" :aria-label="`${g.name || g.id} を外す`" @click="unlink(g.id, g.name)"><Icon name="x" /></button>
              </div>
              <div v-if="openG === g.id" :id="`g-${g.id}`" class="panel stack">
                <p v-if="chErr" class="err" role="alert"><Icon name="alert" size="sm" />{{ chErr }}</p>
                <p v-else-if="!chData" class="small muted" aria-live="polite">読み込み中…</p>
                <template v-else>
                  <p v-if="chData.missing_permissions?.length" class="err" role="alert"><Icon name="alert" size="sm" />Bot に足りない権限: {{ chData.missing_permissions.join('・') }}。招待し直すと直ります</p>
                  <p class="small muted">メンバーを作るときに「新しく作る」を選ぶと、ここで選んだカテゴリにプライベートチャンネルを作ります。上から順に使い、{{ chData.per_category }} 個で満杯になったら次へ。カテゴリは Discord で作ってください。</p>
                  <p v-if="chData.categories_full" class="err" role="alert"><Icon name="alert" size="sm" />カテゴリがいっぱいです。Discord で新しいカテゴリを作って選んでください</p>
                  <fieldset v-if="chData.categories.length" class="cats">
                    <legend class="sr-only">{{ g.name || g.id }} のカテゴリ</legend>
                    <label v-for="c in chData.categories" :key="c.id" class="check">
                      <input v-model="cats" type="checkbox" :value="c.id" />
                      <span class="grow">{{ c.name }}</span><span class="num muted" :class="{ full: c.count >= chData.per_category }">{{ c.count }} / {{ chData.per_category }}</span>
                    </label>
                  </fieldset>
                  <p v-else class="muted">サーバーにカテゴリがありません。Discord で作ってから開き直してください</p>
                  <p v-if="ordered.length && !chData.category_ids.length" class="small muted">保存したら「招待し直す」で、チャンネルを作る権限を Bot に足してください</p>
                  <div class="row">
                    <button class="btn" type="button" :disabled="!dirty || busy" @click="saveCats">保存</button>
                    <a class="btn quiet" :href="st.invite_url!">招待し直す</a>
                  </div>
                </template>
              </div>
            </li>
          </ul>
          <a class="btn start" :class="{ primary: !guilds.length }" :href="st.invite_url!"><Icon name="plus" size="sm" />{{ guilds.length ? 'サーバーを追加' : 'Bot をサーバーに招待' }}</a>
        </section>

        <section v-if="guilds.length" class="section stack" aria-labelledby="to-h">
          <h2 id="to-h">送り先</h2>
          <p v-if="memErr" class="err" role="alert"><Icon name="alert" size="sm" />{{ memErr }}</p>
          <template v-else-if="members">
            <div class="tools">
              <fieldset class="seg">
                <legend class="sr-only">絞り込み</legend>
                <label><input v-model="filter" type="radio" name="mf" value="all" />すべて {{ n.all }}</label>
                <label><input v-model="filter" type="radio" name="mf" value="failed" />届いていない {{ n.failed }}</label>
                <label><input v-model="filter" type="radio" name="mf" value="none" />送り先なし {{ n.none }}</label>
              </fieldset>
              <label class="field"><span class="sr-only">メンバーを探す</span><input v-model="q" type="search" placeholder="名前で探す" autocomplete="off" /></label>
            </div>
            <ul v-if="shown.length" class="list">
              <li v-for="m in shown" :key="m.id">
                <div class="item">
                  <span class="grow"><span class="title">{{ m.name }}</span>
                    <span class="sub"><template v-if="m.channel_id">{{ m.guild_name ?? 'サーバー' }} · #{{ m.channel_name ?? m.channel_id }}</template><template v-else>送り先なし</template></span>
                    <span v-if="m.last_error" class="sub err">{{ m.last_error }}</span>
                    <span v-else-if="m.last_sent_at" class="sub num">{{ timeText(m.last_sent_at) }} に届きました</span></span>
                  <span v-if="m.channel_id" class="badge" :class="memberState(m)">{{ stateText[memberState(m)] }}</span>
                  <button v-if="m.channel_id" class="btn quiet" type="button" :disabled="busy" @click="test(m)">テスト</button>
                  <button class="btn quiet" type="button" :aria-expanded="editId === m.id" :aria-controls="`m-${m.id}`" @click="edit(m)">{{ m.channel_id ? '変える' : '付ける' }}</button>
                </div>
                <div v-if="editId === m.id" :id="`m-${m.id}`" class="panel stack">
                  <DiscordPick v-model="pick" :can-create="!!st.can_create" :name="m.name" :current="m.channel_id" :current-guild="m.guild_id" />
                  <div class="row">
                    <button class="btn primary" type="button" :disabled="busy" @click="saveEdit(m)">保存</button>
                    <button class="btn quiet" type="button" @click="editId = null">やめる</button>
                  </div>
                </div>
              </li>
            </ul>
            <p v-else class="muted">{{ members.length ? '見つかりません' : 'メンバーがいません' }}</p>
          </template>
          <p v-else class="small muted" aria-live="polite">読み込み中…</p>
        </section>

        <section v-if="guilds.length" class="section stack" aria-labelledby="ct-h">
          <h2 id="ct-h">送る内容</h2>
          <label class="check"><input type="checkbox" :checked="st.send_link !== false" @change="setLink" />結果に受け取りリンクを付ける</label>
        </section>
      </template>
    </template>
  </main>
</template>

<style scoped>
.head { display: flex; align-items: baseline; gap: var(--space-3); flex-wrap: wrap; }
.head h2 { margin: 0; }
.botst { display: flex; align-items: center; gap: var(--space-2); margin: 0; color: var(--color-muted-foreground); font-weight: 600; }
.botst.ok { color: var(--color-foreground); }
.dot { width: 8px; height: 8px; border-radius: 50%; background: var(--color-muted-foreground); }
.botst.ok .dot { background: #16a34a; }
.panel { padding: var(--space-3) var(--space-4) var(--space-4); }
.cats { border: 0; padding: 0; margin: 0; display: grid; gap: var(--space-1); }
.check { display: flex; gap: var(--space-3); align-items: center; min-height: 44px; }
.check .grow { flex: 1; min-width: 0; }
.full { color: var(--color-destructive); }
.start { justify-self: start; }
.tools { display: grid; gap: var(--space-2); }
@media (min-width: 720px) { .tools { grid-template-columns: auto minmax(200px, 320px); justify-content: space-between; align-items: center; } }
.item .sub.err { color: var(--color-destructive); white-space: normal; }
.badge.failed { background: var(--color-destructive); color: #fff; }
.badge.none, .badge.unsent { color: var(--color-muted-foreground); }
</style>
