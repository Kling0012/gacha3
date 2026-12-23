// novalidate フォームの aria-invalid / aria-describedby / 永続 role="alert" の紐付け
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const src = (f: string) => readFileSync(new URL(`../src/${f}`, import.meta.url), 'utf8')
const tpl = (f: string) => src(f).match(/<template>([\s\S]*)<\/template>/)?.[1] ?? ''

test('TermsBox は describedBy を受け取りチェックボックスの aria-describedby に渡す', () => {
  const s = src('components/TermsBox.vue')
  assert.match(s, /describedBy\?: string/)
  assert.match(s, /<input[^>]*type="checkbox"[^>]*:aria-invalid="invalid"[^>]*:aria-describedby="describedBy"/)
})

test('Auth.vue は永続 alert id="auth-err" を持ち各入力と TermsBox に紐付ける', () => {
  const t = tpl('views/Auth.vue')
  assert.match(t, /<p id="auth-err" class="err" role="alert"><template v-if="error">/)
  assert.match(t, /<input id="au-email"[^>]*:aria-invalid="!!error"[^>]*:aria-describedby="error \? 'auth-err' : undefined"/)
  assert.match(t, /<input id="au-pass"[^>]*:aria-invalid="!!error"[^>]*:aria-describedby="mode === 'signup' \? \(error \? 'pw-rule auth-err' : 'pw-rule'\) : \(error \? 'auth-err' : undefined\)"/)
  assert.match(t, /<TermsBox[^>]*:described-by="error && !agreed \? 'auth-err' : undefined"/)
})

test('Reset.vue は errorField で対象欄だけ reset-err に紐付け、ヒントを保持する', () => {
  const s = src('views/auth/Reset.vue')
  const t = tpl('views/auth/Reset.vue')
  assert.match(s, /const errorField = ref/)
  assert.match(t, /<p id="reset-err" class="err" role="alert"><template v-if="error">/)
  assert.match(t, /<input id="rs-email"[^>]*:aria-invalid="!!error && \(errorField === 'email' \|\| errorField === 'all'\)"[^>]*:aria-describedby="[^"]*reset-err/)
  assert.match(t, /<input id="rs-code"[^>]*:aria-invalid="!!error && \(errorField === 'code' \|\| errorField === 'all'\)"[^>]*:aria-describedby="[^"]*code-hint[^"]*reset-err/)
  assert.match(t, /<input id="rs-pass"[^>]*:aria-invalid="!!error && \(errorField === 'password' \|\| errorField === 'all'\)"[^>]*:aria-describedby="[^"]*pw-rule reset-err[^"]*pw-rule/)
})

test('Invite.vue は errorField で対象欄だけ invite-err に紐付け、pw-rule を保持する', () => {
  const s = src('views/auth/Invite.vue')
  const t = tpl('views/auth/Invite.vue')
  assert.match(s, /const errorField = ref/)
  assert.match(t, /<p id="invite-err" class="err" role="alert"><template v-if="error">/)
  assert.match(t, /<input id="iv-email"[^>]*:aria-invalid="!!error && \(errorField === 'email' \|\| errorField === 'all'\)"[^>]*:aria-describedby="[^"]*invite-err/)
  assert.match(t, /<input id="iv-pass"[^>]*:aria-invalid="!!error && \(errorField === 'password' \|\| errorField === 'all'\)"[^>]*:aria-describedby="[^"]*pw-rule invite-err[^"]*pw-rule/)
  assert.match(t, /<TermsBox[^>]*:described-by="[^"]*invite-err/)
})

test('SignupEmail.vue は送信・確認の両フォームに永続 alert ID と入力紐付けを持つ', () => {
  const t = tpl('views/auth/SignupEmail.vue')
  assert.match(t, /<p id="se-email-err" class="err" role="alert"><template v-if="err">/)
  assert.match(t, /<p id="se-code-err" class="err" role="alert"><template v-if="err">/)
  assert.match(t, /<input id="se-email"[^>]*:aria-invalid="!!err"[^>]*:aria-describedby="err \? 'se-email-err' : undefined"/)
  assert.match(t, /<input id="se-code"[^>]*:aria-invalid="!!err && \(!needTerms \|\| agreed\)"[^>]*:aria-describedby="[^"]*se-code-err/)
  assert.match(t, /<TermsBox[^>]*:described-by="err && !agreed \? 'se-code-err' : undefined"/)
})

test('Profile.vue は永続 alert id="pf-link-err" を持ち無効なリンク欄のみ紐付ける', () => {
  const s = src('views/account/Profile.vue')
  const t = tpl('views/account/Profile.vue')
  assert.match(t, /<p id="pf-link-err" class="small pf-err" role="alert"><template v-if="linkError">/)
  assert.match(t, /<input v-model="links\[i\]"[^>]*:aria-invalid="!!linkError && !!links\[i\]\.trim\(\) && \(!isHttpUrl\(links\[i\]\) \|\| isTooLongUrl\(links\[i\]\)\)"[^>]*:aria-describedby="linkError && !!links\[i\]\.trim\(\) && \(!isHttpUrl\(links\[i\]\) \|\| isTooLongUrl\(links\[i\]\)\) \? 'pf-link-err' : undefined"/)
  assert.match(s, /\.pf-err:empty \{ display: none; \}/)
})

test('CreateSheet.vue は id="cs-err" をラジオグループと名前欄に紐付ける', () => {
  const t = tpl('components/account/CreateSheet.vue')
  assert.match(t, /<p id="cs-err" class="err" role="alert"><template v-if="err">/)
  assert.match(t, /role="radiogroup" aria-label="プリセット"[^>]*:aria-invalid="[^"]*"[^>]*:aria-describedby="[^"]*cs-err/)
  assert.match(t, /role="radiogroup" aria-label="元のガチャ"[^>]*:aria-invalid="[^"]*"[^>]*:aria-describedby="[^"]*cs-err/)
  assert.match(t, /<input v-model="name"[^>]*:aria-invalid="[^"]*"[^>]*:aria-describedby="[^"]*cs-err/)
})

test('ImportSheet.vue は id="is-err" を持ち group には aria-invalid を付けずチェックボックスに付ける', () => {
  const t = tpl('components/account/ImportSheet.vue')
  assert.match(t, /<p id="is-err" class="err" role="alert"><template v-if="err">/)
  const groupTag = t.match(/<div[^>]*role="group"[^>]*>/)?.[0] ?? ''
  assert.match(groupTag, /:aria-describedby="err \? 'is-err' : undefined"/)
  assert.doesNotMatch(groupTag, /aria-invalid/)
  assert.match(t, /<input v-model="sel" type="checkbox"[^>]*:aria-invalid="!!err"[^>]*:aria-describedby="err \? 'is-err' : undefined"/)
})

test('FilePicker.vue は uid でスコープした alert ID と入力紐付けを持つ', () => {
  const t = tpl('components/account/FilePicker.vue')
  assert.match(t, /<p :id="`fp-err-\$\{uid\}`" class="err" role="alert"><template v-if="error">/)
  assert.match(t, /<input v-model="tLabel"[^>]*:aria-invalid="[^"]*"[^>]*:aria-describedby="[^"]*fp-err-\$\{uid\}/)
  assert.match(t, /<input v-model="tContent"[^>]*:aria-invalid="[^"]*"[^>]*:aria-describedby="[^"]*fp-err-\$\{uid\}/)
})

test('FilesTab.vue は追加フォームと行ごとの編集フォームに永続 alert ID と入力紐付けを持つ', () => {
  const t = tpl('components/account/FilesTab.vue')
  assert.match(t, /<p id="fl-add-err" class="err" role="alert"><template v-if="addErr">/)
  assert.match(t, /<input v-model="tLabel"[^>]*:aria-invalid="[^"]*"[^>]*:aria-describedby="[^"]*fl-add-err/)
  assert.match(t, /<input v-model="tContent"[^>]*:aria-invalid="[^"]*"[^>]*:aria-describedby="[^"]*fl-add-err/)
  assert.match(t, /<p :id="`fl-row-err-\$\{f\.id\}`" class="err" role="alert"><template v-if="rowErr">/)
  assert.match(t, /<input v-model="editName"[^>]*:aria-invalid="!!rowErr && rowErrField === 'name'"[^>]*:aria-describedby="[^"]*fl-row-err-\$\{f\.id\}/)
  assert.match(t, /<input v-model="editStock"[^>]*:aria-invalid="!!rowErr && rowErrField === 'stock'"[^>]*:aria-describedby="[^"]*fl-row-err-\$\{f\.id\}/)
  assert.match(t, /<input v-model="editCost"[^>]*:aria-invalid="!!rowErr && rowErrField === 'cost'"[^>]*:aria-describedby="[^"]*fl-row-err-\$\{f\.id\}/)
})
