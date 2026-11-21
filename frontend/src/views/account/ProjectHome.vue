<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import BackLink from '../../components/BackLink.vue'
import Icon from '../../components/Icon.vue'
import LoadError from '../../components/account/LoadError.vue'
import SetsTab from '../../components/account/SetsTab.vue'
import TargetsTab from '../../components/account/TargetsTab.vue'
import FilesTab from '../../components/account/FilesTab.vue'
import HistoryTab from '../../components/account/HistoryTab.vue'
import { api, type Project } from '../../api/index.ts'
import { toast } from '../../toast.ts'
import { errText } from '../../components/account/util.ts'

const props = defineProps<{ pid: number }>()
const route = useRoute()
const router = useRouter()

const TABS = [
  { v: 'sets', label: 'ガチャ' },
  { v: 'targets', label: 'リスナー' },
  { v: 'files', label: '景品' },
  { v: 'history', label: '履歴' },
] as const
type Tab = (typeof TABS)[number]['v']
const tab = computed<Tab>(() => (TABS.find((t) => t.v === route.query.tab)?.v ?? 'sets'))
const setTab = (v: Tab) => router.replace({ query: v === 'sets' ? {} : { tab: v } })

const project = ref<Project | null>(null)
const loadErr = ref<unknown>(null)
const settings = ref(false)
const newName = ref('')
const error = ref('')
const busy = ref(false)

watch(() => props.pid, async () => {
  project.value = null; loadErr.value = null; settings.value = false
  try { project.value = await api.getProject(props.pid); newName.value = project.value.name } catch (e) { loadErr.value = e }
}, { immediate: true })

async function rename() {
  error.value = ''
  busy.value = true
  try { project.value = await api.updateProject(props.pid, { name: newName.value }); settings.value = false; toast('名前を変えました') } catch (e) { error.value = errText(e, '変えられませんでした') } finally { busy.value = false }
}
async function setPublic(v: boolean) {
  busy.value = true
  try { await api.updateProject(props.pid, { allow_search: v }); if (project.value) project.value.allow_search = v; toast(v ? '公開一覧に出しました' : '公開一覧から外しました') } catch (e) { error.value = errText(e, '変えられませんでした') } finally { busy.value = false }
}
async function del() {
  if (!project.value || !confirm(`「${project.value.name}」を、ガチャ・景品・リスナー・履歴ごと消します`)) return
  try { await api.deleteProject(props.pid); toast('消しました'); router.replace('/p') } catch (e) { error.value = errText(e, '消せませんでした') }
}
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <header class="bar">
      <BackLink to="/p" label="プロジェクト一覧へ" />
      <h1>{{ project?.name ?? 'プロジェクト' }}</h1>
      <button v-if="project" class="btn icon quiet" type="button" aria-label="プロジェクトの設定" :aria-expanded="settings" aria-controls="pj-settings" @click="settings = !settings">
        <Icon name="settings" />
      </button>
    </header>

    <LoadError v-if="loadErr" :error="loadErr" />

    <template v-else>
      <section v-if="settings && project" id="pj-settings" class="settings stack" aria-label="プロジェクトの設定">
        <form class="row end" novalidate @submit.prevent="rename">
          <label class="field grow">プロジェクトの名前
            <input v-model="newName" maxlength="60" autocomplete="off" :aria-invalid="!!error" aria-describedby="pj-err" />
          </label>
          <button class="btn" type="submit" :disabled="busy || !newName.trim() || newName.trim() === project.name">変える</button>
        </form>
        <label class="check"><input type="checkbox" :checked="project.allow_search !== false" :disabled="busy" @change="setPublic(($event.target as HTMLInputElement).checked)" />公開一覧に出す</label>
        <RouterLink class="btn quiet" :to="`/p/${pid}/discord`"><Icon name="link" size="sm" />Discord Bot</RouterLink>
        <p id="pj-err" class="err" role="alert"><template v-if="error"><Icon name="alert" size="sm" />{{ error }}</template></p>
        <button class="btn quiet danger del" type="button" @click="del"><Icon name="trash" size="sm" />このプロジェクトを消す</button>
      </section>

      <fieldset class="seg tabs" aria-label="表示する物">
        <label v-for="t in TABS" :key="t.v"><input type="radio" name="pj-tab" :value="t.v" :checked="tab === t.v" @change="setTab(t.v)" />{{ t.label }}</label>
      </fieldset>

      <SetsTab v-if="tab === 'sets'" :key="pid" :pid="pid" />
      <TargetsTab v-else-if="tab === 'targets'" :key="pid" :pid="pid" />
      <FilesTab v-else-if="tab === 'files'" :key="pid" :pid="pid" />
      <HistoryTab v-else :key="pid" :pid="pid" :project-name="project?.name ?? 'プロジェクト'" />
    </template>
  </main>
</template>

<style scoped>
.settings { padding: var(--space-4); margin-bottom: var(--space-4); background: var(--color-card); border: 1px solid var(--color-border); border-radius: var(--radius-lg); gap: var(--space-2); }
.end { align-items: flex-end; }
.del { justify-self: start; }
.check { display: flex; gap: var(--space-2); align-items: center; min-height: 44px; }
</style>
