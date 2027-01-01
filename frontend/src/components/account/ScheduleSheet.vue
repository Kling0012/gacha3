<script setup lang="ts">
// 配信予定の追加・編集のシート（#391）。回から開いた時は、その日だけ休む・休みの取り消しもできる
import { computed, reactive, ref, watch } from 'vue'
import Icon from '../Icon.vue'
import FormField from '../FormField.vue'
import { api, type Occurrence, type Schedule } from '../../api/index.ts'
import { WEEKDAYS, dayLabel, emptyForm, formOf, scheduleInput, timeRange, validateScheduleFields, weekdayOf, type ScheduleField, type ScheduleForm } from '../../domain/schedule.ts'
import { useFieldValidation } from '../../composables/formValidation.ts'
import { useSheet } from '../../composables/sheet.ts'
import { toast } from '../../toast.ts'
import { errText } from './util.ts'

const emit = defineEmits<{ changed: [] }>()
const dlg = ref<HTMLDialogElement>()
const formEl = ref<HTMLFormElement>()
const sh = useSheet(dlg)
const v = useFieldValidation<ScheduleField>(formEl)
const editing = ref<Schedule | null>(null)
const from = ref<Occurrence | null>(null)
const f = reactive<ScheduleForm>(emptyForm('2026-01-01'))
const busy = ref(false)
const err = ref('')
const nextDay = computed(() => !!f.start_time && !!f.end_time && f.end_time <= f.start_time)
// 1 回だけの日付を変えたら、毎週に切り替えた時の開始日と曜日も合わせる
watch(() => f.date, (d) => { if (f.kind === 'once' && d) { f.starts_on = d; f.weekdays = [weekdayOf(d)] } })
watch(() => f.kind, () => { v.clear('date'); v.clear('weekdays'); v.clear('starts_on'); v.clear('ends_on') })

function show(s: Schedule | null, o: Occurrence | null, form: ScheduleForm) { editing.value = s; from.value = o; Object.assign(f, form); err.value = ''; v.clearAll(); sh.open() }
defineExpose({ openNew: (date: string) => show(null, null, emptyForm(date)), openEdit: (s: Schedule, o: Occurrence) => show(s, o, formOf(s)) })

async function run(act: () => Promise<unknown>, done: string, failed: string) {
  busy.value = true; err.value = ''
  try { await act(); sh.close(); toast(done); emit('changed') }
  catch (e) { err.value = errText(e, failed) }
  finally { busy.value = false }
}
function save() {
  err.value = ''
  const body = scheduleInput(f), s = editing.value
  if (!v.applyErrors(validateScheduleFields(body))) return
  // 更新は全部の置き換えなので、画面に欄の無い timezone は今の値を送る
  void run(() => (s ? api.updateSchedule(s.id, { ...body, timezone: s.timezone }) : api.createSchedule(body)), '保存しました', '保存できませんでした')
}
function remove() {
  const s = editing.value
  if (!s || !confirm(s.kind === 'weekly' ? `毎週の予定「${s.title}」を全部の回ごと削除します` : `「${s.title}」を削除します`)) return
  void run(() => api.deleteSchedule(s.id), '削除しました', '削除できませんでした')
}
function skip(on: boolean) {
  const s = editing.value, o = from.value
  if (!s || !o) return
  void run(() => (on ? api.skipDate(s.id, o.date) : api.unskipDate(s.id, o.date)), on ? '休みにしました' : '休みを取り消しました', '変更できませんでした')
}
</script>

<template>
  <dialog ref="dlg" class="sheet" aria-labelledby="sc-sh-h" @cancel="sh.onCancel">
    <div class="sheet-grab" v-on="sh.grab"><span class="sheet-grip" aria-hidden="true" /><div class="sheet-head"><h2 id="sc-sh-h">{{ editing ? '予定の編集' : '予定の追加' }}</h2><button class="btn icon quiet" type="button" aria-label="閉じる" @click="sh.close()"><Icon name="x" /></button></div></div>
    <div v-if="from" class="sc-occ">
      <p class="num">{{ dayLabel(from.date) }} {{ timeRange(from) }} <span v-if="from.skipped" class="badge">休み</span></p>
      <button v-if="from.skipped" class="btn" type="button" :disabled="busy" @click="skip(false)">休みを取り消す</button>
      <button v-else-if="editing?.kind === 'weekly'" class="btn" type="button" :disabled="busy" @click="skip(true)">この日だけ休む</button>
    </div>
    <form ref="formEl" class="stack" novalidate @submit.prevent="save">
      <FormField id="sc-title" label="題名" required :error="v.errors.title">
        <template #default="{ id, describedBy, invalid }">
          <input :id="id" v-model="f.title" maxlength="100" autocomplete="off" required :aria-invalid="invalid" :aria-describedby="describedBy" @input="v.clear('title')" />
        </template>
      </FormField>
      <fieldset class="seg" aria-label="繰り返し">
        <label><input v-model="f.kind" type="radio" name="sc-kind" value="once" />1 回だけ</label>
        <label><input v-model="f.kind" type="radio" name="sc-kind" value="weekly" />毎週</label>
      </fieldset>
      <FormField v-if="f.kind === 'once'" id="sc-date" label="日付" required :error="v.errors.date">
        <template #default="{ id, describedBy, invalid }">
          <input :id="id" v-model="f.date" type="date" required :aria-invalid="invalid" :aria-describedby="describedBy" @input="v.clear('date')" />
        </template>
      </FormField>
      <template v-else>
        <div class="field">
          <fieldset class="sc-week-days" :aria-invalid="!!v.errors.weekdays" :aria-describedby="v.errors.weekdays ? 'sc-weekdays-err' : undefined">
            <legend class="ac-lbl">曜日</legend>
            <label v-for="(w, i) in WEEKDAYS" :key="w" class="fchip"><input v-model="f.weekdays" type="checkbox" :value="i" @change="v.clear('weekdays'); v.clear('ends_on')" />{{ w }}</label>
          </fieldset>
          <p v-if="v.errors.weekdays" id="sc-weekdays-err" class="err" role="alert"><Icon name="alert" size="sm" /><span>{{ v.errors.weekdays }}</span></p>
        </div>
        <div class="grid2">
          <FormField id="sc-starts-on" label="開始日" required :error="v.errors.starts_on">
            <template #default="{ id, describedBy, invalid }">
              <input :id="id" v-model="f.starts_on" type="date" required :aria-invalid="invalid" :aria-describedby="describedBy" @input="v.clear('starts_on'); v.clear('ends_on')" />
            </template>
          </FormField>
          <FormField id="sc-ends-on" label="終了日" :error="v.errors.ends_on" hint-id="sc-ends-hint">
            <template #default="{ id, describedBy, invalid }">
              <input :id="id" v-model="f.ends_on" type="date" :min="f.starts_on" :aria-invalid="invalid" :aria-describedby="describedBy" @input="v.clear('ends_on')" />
            </template>
          </FormField>
        </div>
        <p id="sc-ends-hint" class="hint">終了日は空欄でも保存できます</p>
      </template>
      <div class="grid2">
        <FormField id="sc-start-time" label="開始時刻" required :error="v.errors.start_time">
          <template #default="{ id, describedBy, invalid }">
            <input :id="id" v-model="f.start_time" type="time" required :aria-invalid="invalid" :aria-describedby="describedBy" @input="v.clear('start_time')" />
          </template>
        </FormField>
        <FormField id="sc-end-time" label="終了時刻" required :error="v.errors.end_time">
          <template #default="{ id, describedBy, invalid }">
            <input :id="id" v-model="f.end_time" type="time" required :aria-invalid="invalid" :aria-describedby="describedBy" @input="v.clear('end_time')" />
          </template>
        </FormField>
      </div>
      <p v-if="nextDay" class="hint">翌日の {{ f.end_time }} に終了します</p>
      <label class="check sc-public"><input v-model="f.is_public" type="checkbox" />公開</label>
      <p class="err" role="alert"><template v-if="err"><Icon name="alert" size="sm" />{{ err }}</template></p>
      <button class="btn primary block" type="submit" :disabled="busy">保存</button>
      <button v-if="editing" class="btn danger block" type="button" :disabled="busy" @click="remove">削除</button>
    </form>
  </dialog>
</template>

<style scoped>
.sc-occ { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: var(--space-2); padding: var(--space-2) var(--space-3); border: 1px solid var(--color-border); border-radius: var(--radius-md); background: var(--color-card); }
.sc-occ > p { font-weight: 600; }
.sc-week-days { display: flex; flex-wrap: wrap; gap: var(--space-1); min-width: 0; margin: 0; padding: 0; border: 0; }
.sc-week-days .fchip { justify-content: center; min-width: 44px; }
.sc-week-days[aria-invalid="true"] .fchip { border-color: var(--color-destructive); }
.sc-week-days .fchip:has(input:checked) { background: var(--color-muted); font-weight: 700; box-shadow: inset 0 0 0 1px var(--color-foreground); }
.sc-public { display: flex; align-items: center; gap: var(--space-2); min-height: 44px; font-weight: 600; }
</style>
