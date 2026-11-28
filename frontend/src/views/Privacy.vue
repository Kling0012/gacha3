<script setup lang="ts">
// 本文は master の frontend/src/views/PrivacyPolicyView.vue と同じ（変えるときは両方）
// 見た目は規約と同じ mock の viewDoc: 左に目次、右に本文
import PubShell from '../components/PubShell.vue'
import Icon from '../components/Icon.vue'
import { jumpTo } from '../domain/jump.ts'

const SECS: { h: string; p: string[] }[] = [
  { h: '適用範囲', p: ['本ポリシーでいう「本サービス」は、ガチャボックスとその運用バックアップ機能です。本ポリシーは、本サービスにおける情報の取り扱いに適用されます。'] },
  { h: 'Google Driveで取り扱う情報', p: [
    '本サービスは、障害復旧を目的として、暗号化したデータベースバックアップ、暗号化したアップロードファイルのバックアップ、および整合性確認用のハッシュ情報をGoogle Driveへ保存します。',
    'Google Driveへのアクセスには、アプリ自身が作成したファイルのみを作成・参照・更新できる限定権限を使用し、それ以外のDriveファイルを収集しません。',
  ] },
  { h: '利用目的', p: ['取得した権限と情報は、バックアップの保存、完全性確認、障害時の復元、およびバックアップ運用の保守にのみ使用します。'] },
  { h: '保存と安全管理', p: ['バックアップはGoogle Driveへの送信前に暗号化します。Google Drive上の内容を復号して整合性を確認できた場合に限り、所定期間を経過したローカルバックアップを削除します。認証情報はアクセスを制限したサーバー領域で管理します。'] },
  { h: '第三者提供', p: ['法令に基づく場合を除き、取り扱う情報を販売または第三者へ提供しません。バックアップ保存先としてGoogle Driveを利用するため、Googleの規約およびプライバシーポリシーが適用されます。'] },
  { h: '保存期間と削除', p: ['Google Drive上のバックアップは、障害復旧に必要な期間または保存容量の範囲内で保持し、運用上不要となったものを削除します。Googleアカウントの権限設定から本サービスのアクセス権を取り消すこともできます。'] },
  { h: 'お問い合わせ', p: ['本ポリシーおよび情報の取り扱いに関するお問い合わせは、OAuth同意画面に記載されたサポート窓口または本サービスの管理者へご連絡ください。'] },
  { h: '改定', p: ['運用内容や法令の変更に応じて本ポリシーを改定することがあります。重要な変更は、本ページ上で告知します。'] },
]
</script>

<template>
  <PubShell>
    <div class="doc-grid">
      <nav class="card doc-toc" aria-label="目次">
        <p class="doc-toc-h">目次</p>
        <ol><li v-for="(s, i) in SECS" :key="s.h"><a :href="`#pv-${i}`" @click.prevent="jumpTo(`pv-${i}`)">{{ s.h }}</a></li></ol>
      </nav>
      <article class="doc">
        <RouterLink class="linkish up" to="/"><Icon name="back" size="sm" />トップへ</RouterLink>
        <h1>プライバシーポリシー</h1>
        <p class="small muted">最終更新日: 2026年9月6日</p>
        <section v-for="(s, i) in SECS" :key="s.h" class="doc-sec"><h2 :id="`pv-${i}`" tabindex="-1">{{ i + 1 }}. {{ s.h }}</h2><p v-for="(t, k) in s.p" :key="k">{{ t }}</p></section>
      </article>
    </div>
  </PubShell>
</template>
