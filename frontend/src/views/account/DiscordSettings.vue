<script setup lang="ts">
// Discord 連携のページ（配信者全体、/discord、docs/design/mock の viewDiscord）。2026-11-22 利用者「Discord 用のダッシュボード、設定画面ないよね」→「複数」「OK」。
// サーバー（複数をつなぐ・外す・カテゴリ）／イベント（引いた結果を送るサーバー、2026-11-23 案 A）／
// 送り先（サーバーごとの、メンバーの送り先と届いたか、付け替え・テスト）／送る内容。
// Bot の無いサイトでは準備中とだけ出す。チャンネルの作成・削除はここでは持たない（作成は参加者を追加する場面）。
import { computed, onMounted, ref, watch } from 'vue'
import Icon from '../../components/Icon.vue'
import PlanHint from '../../components/PlanHint.vue'
import { discordHint } from '../../domain/planHint.ts'
import { features } from '../../store/features.ts'
import SettingsTabs from '../../components/SettingsTabs.vue'
import LoadError from '../../components/account/LoadError.vue'
import DiscordPick from '../../components/account/DiscordPick.vue'
import { api, ApiError, type DiscordChannels, type DiscordForTarget, type DiscordMember, type DiscordProjectGuild, type DiscordState } from '../../api/index.ts'
import { toast } from '../../toast.ts'
import { useConfirm } from '../../composables/confirm.ts'
import { paid } from '../../api/paid.ts'

const { confirm } = useConfirm()
import { errText, timeText } from '../../components/account/util.ts'
import { counts, filterMembers, memberState, type MemberFilter } from '../../domain/discordMembers.ts'
import { NO_CATEGORY, toVisible } from '../../domain/discordVisible.ts'

const st = ref<DiscordState | null>(null)
const loadErr = ref<unknown>(null)
const members = ref<DiscordMember[] | null>(null)
const memErr = ref('')

const projects = ref<DiscordProjectGuild[] | null>(null)
// 送り先の一覧で見ているサーバー
const mg = ref('')
async function load() {
  loadErr.value = null
  try {
    st.value = await api.discordState()
    const gs = st.value.guilds ?? []
    if (st.value.enabled && gs.length) {
      if (!gs.some((g) => g.id === mg.value)) mg.value = gs[0].id
      await Promise.all([loadMembers(), loadProjects()])
    } else { members.value = null; projects.value = null }
  } catch (e) { loadErr.value = e }
}
async function loadMembers() {
  memErr.value = ''
  try { members.value = await api.discordMembers(mg.value || undefined) } catch (e) { memErr.value = errText(e, '一覧を読めませんでした') }
}
async function loadProjects() {
  try { projects.value = await api.discordProjects() } catch { projects.value = [] }
}
watch(mg, (v, old) => { if (old && v !== old) { editId.value = null; members.value = null; loadMembers() } })

// ---- イベントごとの、引いた結果を送るサーバー。選んでいなければ送らない
async function setProjectGuild(p: DiscordProjectGuild, gid: string) {
  const v = gid || null
  try { await api.saveProjectDiscordGuild(p.id, v); p.guild_id = v; toast(v ? `${p.name} の結果を送るサーバーを設定しました` : `${p.name} の結果を送らないようにしました`) }
  catch (e) { toast(errText(e, '保存できませんでした')) }
}
onMounted(load)
const guilds = computed(() => st.value?.guilds ?? [])
// 有効にできるサーバーの数（有料化、BILLING_ENABLED の設置だけ。null なら今まで通り全部に送る）
const slots = computed(() => st.value?.slots ?? null)
const activeGuilds = computed(() => guilds.value.filter((g) => g.active !== false))
const onCount = computed(() => guilds.value.filter((g) => g.enabled !== false).length)
// 枠が足りず断られた（402）サーバーの行に、プランの案内を添える
const full = ref<{ id: string; text: string | null } | null>(null)
async function setEnabled(id: string, el: HTMLInputElement) {
  const on = el.checked
  try { st.value = await paid.setGuildEnabled(id, on); full.value = null; await loadProjects(); toast(on ? '有効化しました' : '無効化しました') }
  catch (e) {
    el.checked = !on; toast(errText(e, '変更できませんでした'))
    if (e instanceof ApiError && e.status === 402) full.value = { id, text: discordHint(features.value.billing, await paid.plan().catch(() => null)) }
  }
}

// ---- サーバーごとのカテゴリ（開いた 1 つだけ読む）
const openG = ref<string | null>(null)
const chData = ref<DiscordChannels | null>(null)
const chErr = ref('')
const cats = ref<string[]>([])
const vis = ref<string[]>([])
const allKeys = computed(() => [...(chData.value?.categories ?? []).map((c) => c.id), NO_CATEGORY])
const busy = ref(false)
async function toggleG(id: string) {
  if (openG.value === id) { openG.value = null; return }
  openG.value = id; chData.value = null; chErr.value = ''
  try { chData.value = await api.discordChannels(id); cats.value = [...chData.value.category_ids]; vis.value = chData.value.visible_category_ids ?? [...allKeys.value] } catch (e) { chErr.value = errText(e, 'チャンネルを読めませんでした') }
}
const ordered = computed(() => (chData.value?.categories ?? []).map((c) => c.id).filter((id) => cats.value.includes(id)))
const visOut = computed(() => toVisible(vis.value, allKeys.value))
const dirty = computed(() => !!chData.value && (ordered.value.join() !== chData.value.category_ids.join() || JSON.stringify(visOut.value) !== JSON.stringify(chData.value.visible_category_ids ?? null)))
async function saveCats() {
  if (!openG.value) return
  busy.value = true
  try { await api.saveDiscordSettings({ guild_id: openG.value, category_ids: ordered.value, visible_category_ids: visOut.value }); toast('保存しました'); chData.value!.category_ids = [...ordered.value]; chData.value!.visible_category_ids = visOut.value; st.value = await api.discordState() }
  catch (e) { toast(errText(e, '保存できませんでした')) } finally { busy.value = false }
}
async function unlink(id: string, name: string | null) {
  if (!await confirm({
    title: `「${name || id}」との連携を外しますか？`,
    message: 'このサーバーに送っていた参加者の送り先も外れます。Discord のチャンネルは削除しません。',
    confirmLabel: '連携を外す',
    tone: 'danger',
  })) return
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
  try { await api.setMemberChannel(m.id, pick.value, mg.value || undefined); editId.value = null; toast(pick.value ? '送り先を変更しました' : '送り先を外しました'); await loadMembers() }
  catch (e) { toast(errText(e, '変更できませんでした')) } finally { busy.value = false }
}
async function test(m: DiscordMember) {
  busy.value = true
  try { const r = await api.testMember(m.id, mg.value || undefined); toast(r.ok ? `${m.name} さんのチャンネルに送りました` : `送れませんでした: ${r.error}`); await loadMembers() }
  catch (e) { toast(errText(e, '送れませんでした')) } finally { busy.value = false }
}
const catText = (g: { category_ids: string[] }) => (g.category_ids.length ? `チャンネルの作成先のカテゴリ ${g.category_ids.length}` : 'チャンネルの作成先のカテゴリなし')
const stateText: Record<string, string> = { ok: '届いています', failed: '届いていません', none: '送り先なし', unsent: 'まだ送っていません' }

// ---- 送る内容
async function setLink(e: Event) {
  const v = (e.target as HTMLInputElement).checked
  try { await api.saveDiscordPrefs({ send_link: v }); if (st.value) st.value.send_link = v; toast('保存しました') } catch (err) { toast(errText(err, '保存できませんでした')) }
}
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <SettingsTabs>
      <header class="ph">
        <div class="ph-t">
          <h1>Discord 連携</h1>
          <p class="ph-lead">参加者ごとのチャンネルへ、抽選結果と受け取りリンクを自動で送ります。</p>
        </div>
      </header>

      <LoadError v-if="loadErr" :error="loadErr" />
      <div v-else-if="st" class="acct-stack">
        <section v-if="!st.enabled" class="card"><div class="empty ac-empty"><Icon name="lock" /><p>準備中です。</p></div></section>
        <template v-else>
          <section class="card" aria-labelledby="sv-h">
            <div class="card-h">
              <h2 id="sv-h">サーバー</h2>
              <span v-if="st.bot" class="badge" :class="st.bot.online ? 'ok' : 'bad'" role="status">{{ st.bot.online ? `${st.bot.user ?? 'Bot'} が接続中` : 'Bot が停止しています' }}</span>
              <span v-if="slots != null && guilds.length" class="badge num" :class="{ hot: onCount >= slots }">有効 {{ st.reselect ? activeGuilds.length : onCount }} / {{ slots }}</span>
            </div>
            <p v-if="st.reselect" class="err ac-note" role="alert"><Icon name="alert" size="sm" />有効化できるサーバーの数が変わりました。送信するサーバーを選び直してください。選び直すまでは先に連携した {{ slots }} 件へ送信します。</p>
            <div v-if="!guilds.length" class="card-b">
              <ol class="ac-how">
                <li><span class="ac-step-n num">1</span><span>特典配布用のサーバーに Bot を招待</span></li>
                <li><span class="ac-step-n num">2</span><span>参加者ごとに送り先のチャンネルを設定</span></li>
              </ol>
            </div>
            <p v-else class="small muted ac-note">特典配布用のサーバーに Bot を招待すると、参加者を追加する時に送り先のチャンネルを設定できます。抽選の結果と受け取りリンクがそこに届きます。</p>
            <ul v-if="guilds.length" class="list">
              <li v-for="g in guilds" :key="g.id">
                <div class="item wrap">
                  <label v-if="slots != null" class="ac-switch grow">
                    <input type="checkbox" role="switch" :checked="st.reselect ? false : g.enabled !== false" @change="setEnabled(g.id, $event.target as HTMLInputElement)" />
                    <span class="grow"><span class="title">{{ g.name || g.id }}</span><span class="sub">{{ (st.reselect ? false : g.enabled !== false) ? '送信する' : '送信しない' }} · {{ catText(g) }}</span></span>
                  </label>
                  <span v-else class="grow"><span class="title">{{ g.name || g.id }}</span>
                    <span class="sub">{{ catText(g) }}</span></span>
                  <button class="btn quiet" type="button" :aria-expanded="openG === g.id" :aria-controls="`g-${g.id}`" @click="toggleG(g.id)">カテゴリ</button>
                  <button class="btn icon quiet" type="button" :aria-label="`${g.name || g.id} を外す`" @click="unlink(g.id, g.name)"><Icon name="x" /></button>
                </div>
                <PlanHint v-if="full?.id === g.id" class="ac-hint" kind="discord" :text="full.text" />
                <div v-if="openG === g.id" :id="`g-${g.id}`" class="ac-sub-panel stack">
                  <p v-if="chErr" class="err" role="alert"><Icon name="alert" size="sm" />{{ chErr }}</p>
                  <p v-else-if="!chData" class="small muted" aria-live="polite">読み込み中…</p>
                  <template v-else>
                    <p v-if="chData.missing_permissions?.length" class="err" role="alert"><Icon name="alert" size="sm" />{{ chData.missing_permissions.join('・') }} の権限が Bot にありません。「招待し直す」から権限を設定し直せます。</p>
                    <p v-if="chData.categories_full" class="err" role="alert"><Icon name="alert" size="sm" />カテゴリがいっぱいです。Discord で新しいカテゴリを作成して選んでください。</p>
                    <table class="ac-cats">
                      <caption class="sr-only">{{ g.name || g.id }} のカテゴリ</caption>
                      <thead><tr><th scope="col">カテゴリ</th><th scope="col" class="c">送り先の一覧に表示</th><th scope="col" class="c">チャンネルの作成先</th></tr></thead>
                      <tbody>
                        <tr v-for="c in chData.categories" :key="c.id">
                          <th scope="row"><span class="cn">{{ c.name }}</span><span class="num muted small" :class="{ full: c.count >= chData.per_category }">{{ c.count }} / {{ chData.per_category }}</span></th>
                          <td class="c"><input v-model="vis" type="checkbox" :value="c.id" :aria-label="`${c.name} を送り先の一覧に表示`" /></td>
                          <td class="c"><input v-model="cats" type="checkbox" :value="c.id" :aria-label="`${c.name} をチャンネルの作成先にする`" /></td>
                        </tr>
                        <tr>
                          <th scope="row"><span class="cn muted">カテゴリなし</span></th>
                          <td class="c"><input v-model="vis" type="checkbox" :value="NO_CATEGORY" aria-label="カテゴリなしのチャンネルを送り先の一覧に表示" /></td>
                          <td class="c" />
                        </tr>
                      </tbody>
                    </table>
                    <p v-if="!chData.categories.length" class="small muted">新しいチャンネルを作成するには、Discord でカテゴリを作成してから開き直してください。</p>
                    <p v-if="!vis.length" class="err" role="alert"><Icon name="alert" size="sm" />表示するカテゴリを 1 つ以上選んでください。</p>
                    <div class="ac-acts">
                      <button class="btn" type="button" :disabled="!dirty || busy || !vis.length" @click="saveCats">保存</button>
                      <a class="btn quiet" :href="st.invite_url!">招待し直す</a>
                    </div>
                  </template>
                </div>
              </li>
            </ul>
            <div class="ac-foot">
              <a class="btn" :class="{ primary: !guilds.length }" :href="st.invite_url!"><Icon name="plus" size="sm" />{{ guilds.length ? 'サーバーを追加' : 'Bot をサーバーに招待' }}</a>
            </div>
          </section>

          <section v-if="guilds.length" class="card" aria-labelledby="pj-h">
            <div class="card-h"><h2 id="pj-h">イベント</h2><span class="small muted">結果を送るサーバー</span></div>
            <ul v-if="projects?.length" class="list">
              <li v-for="p in projects" :key="p.id">
                <label class="item wrap">
                  <span class="grow title">{{ p.name }}</span>
                  <select class="ac-pj-sel" :value="p.guild_id ?? ''" :aria-label="`${p.name} の結果を送るサーバー`" @change="setProjectGuild(p, ($event.target as HTMLSelectElement).value)">
                    <option value="">送らない</option>
                    <option v-for="g in activeGuilds" :key="g.id" :value="g.id">{{ g.name || g.id }}</option>
                  </select>
                </label>
              </li>
            </ul>
            <p v-else-if="projects" class="card-b muted">イベントがありません。</p>
            <p v-else class="card-b small muted" aria-live="polite">読み込み中…</p>
          </section>

          <section v-if="guilds.length" class="card" aria-labelledby="to-h">
            <div class="card-h"><h2 id="to-h">送り先</h2></div>
            <p v-if="memErr" class="err card-b" role="alert"><Icon name="alert" size="sm" />{{ memErr }}</p>
            <template v-else-if="members">
              <div class="card-b ac-tools" :class="{ many: guilds.length > 1 }">
                <label v-if="guilds.length > 1" class="field">サーバー
                  <select v-model="mg"><option v-for="g in guilds" :key="g.id" :value="g.id">{{ g.name || g.id }}</option></select>
                </label>
                <fieldset class="seg">
                  <legend class="sr-only">絞り込み</legend>
                  <label><input v-model="filter" type="radio" name="mf" value="all" />すべて {{ n.all }}</label>
                  <label><input v-model="filter" type="radio" name="mf" value="failed" />届いていない {{ n.failed }}</label>
                  <label><input v-model="filter" type="radio" name="mf" value="none" />送り先なし {{ n.none }}</label>
                </fieldset>
                <label class="field"><span class="sr-only">参加者を検索</span><input v-model="q" type="search" placeholder="名前で検索" autocomplete="off" /></label>
              </div>
              <ul v-if="shown.length" class="list ac-foot-b">
                <li v-for="m in shown" :key="m.id">
                  <div class="item wrap">
                    <span class="grow"><span class="title">{{ m.name }}</span>
                      <span class="sub"><template v-if="m.channel_id">{{ m.guild_name ?? 'サーバー' }} · #{{ m.channel_name ?? m.channel_id }}</template><template v-else>送り先なし</template></span>
                      <span v-if="m.last_error" class="sub err">{{ m.last_error }}</span>
                      <span v-else-if="m.last_sent_at" class="sub num">{{ timeText(m.last_sent_at) }} に届きました</span></span>
                    <span v-if="m.channel_id" class="badge" :class="memberState(m) === 'ok' ? 'ok' : memberState(m) === 'failed' ? 'bad' : ''">{{ stateText[memberState(m)] }}</span>
                    <button v-if="m.channel_id" class="btn quiet" type="button" :disabled="busy" @click="test(m)">テスト</button>
                    <button class="btn quiet" type="button" :aria-expanded="editId === m.id" :aria-controls="`m-${m.id}`" @click="edit(m)">{{ m.channel_id ? '変更' : '設定' }}</button>
                  </div>
                  <div v-if="editId === m.id" :id="`m-${m.id}`" class="ac-sub-panel stack">
                    <DiscordPick v-model="pick" :can-create="!!st.can_create" :name="m.name" :current="m.channel_id" :current-guild="mg" lock-guild />
                    <div class="ac-acts">
                      <button class="btn primary" type="button" :disabled="busy" @click="saveEdit(m)">保存</button>
                      <button class="btn quiet" type="button" @click="editId = null">取り消し</button>
                    </div>
                  </div>
                </li>
              </ul>
              <p v-else class="card-b muted ac-foot-b">{{ members.length ? '見つかりません' : '参加者がいません' }}</p>
            </template>
            <p v-else class="card-b small muted" aria-live="polite">読み込み中…</p>
          </section>

          <section v-if="guilds.length" class="card" aria-labelledby="ct-h">
            <div class="card-h"><h2 id="ct-h">送る内容</h2></div>
            <div class="card-b"><label class="check"><input type="checkbox" :checked="st.send_link !== false" @change="setLink" />結果に受け取りリンクを含める</label></div>
          </section>
        </template>
      </div>
    </SettingsTabs>
  </main>
</template>
