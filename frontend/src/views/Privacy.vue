<script setup lang="ts">
import BackLink from '../components/BackLink.vue'
// 本文は master の frontend/src/views/PrivacyPolicyView.vue と同じ（変えるときは両方）
</script>

<template>
  <main id="main" class="page" tabindex="-1">
    <header class="bar">
      <BackLink to="/" label="トップへ" />
      <h1>プライバシーポリシー</h1>
    </header>

    <article class="doc">
      <p class="muted small">最終更新日: 2026年9月6日</p>

      <section>
        <h2>1. 適用範囲</h2>
        <p>本ポリシーでいう「本サービス」は、ガチャボックスとその運用バックアップ機能です。本ポリシーは、本サービスにおける情報の取り扱いに適用されます。</p>
      </section>

      <section>
        <h2>2. Google Driveで取り扱う情報</h2>
        <p>本サービスは、障害復旧を目的として、暗号化したデータベースバックアップ、暗号化したアップロードファイルのバックアップ、および整合性確認用のハッシュ情報をGoogle Driveへ保存します。</p>
        <p>Google Driveへのアクセスには、アプリ自身が作成したファイルのみを作成・参照・更新できる限定権限を使用し、それ以外のDriveファイルを収集しません。</p>
      </section>

      <section>
        <h2>3. 利用目的</h2>
        <p>取得した権限と情報は、バックアップの保存、完全性確認、障害時の復元、およびバックアップ運用の保守にのみ使用します。</p>
      </section>

      <section>
        <h2>4. 保存と安全管理</h2>
        <p>バックアップはGoogle Driveへの送信前に暗号化します。Google Drive上の内容を復号して整合性を確認できた場合に限り、所定期間を経過したローカルバックアップを削除します。認証情報はアクセスを制限したサーバー領域で管理します。</p>
      </section>

      <section>
        <h2>5. 第三者提供</h2>
        <p>法令に基づく場合を除き、取り扱う情報を販売または第三者へ提供しません。バックアップ保存先としてGoogle Driveを利用するため、Googleの規約およびプライバシーポリシーが適用されます。</p>
      </section>

      <section>
        <h2>6. 保存期間と削除</h2>
        <p>Google Drive上のバックアップは、障害復旧に必要な期間または保存容量の範囲内で保持し、運用上不要となったものを削除します。Googleアカウントの権限設定から本サービスのアクセス権を取り消すこともできます。</p>
      </section>

      <section>
        <h2>7. お問い合わせ</h2>
        <p>本ポリシーおよび情報の取り扱いに関するお問い合わせは、OAuth同意画面に記載されたサポート窓口または本サービスの管理者へご連絡ください。</p>
      </section>

      <section>
        <h2>8. 改定</h2>
        <p>運用内容や法令の変更に応じて本ポリシーを改定することがあります。重要な変更は、本ページ上で告知します。</p>
      </section>
    </article>
  </main>
</template>

<style scoped>
.doc { display: grid; gap: var(--space-8); max-width: 40em; line-height: 1.8; }
.doc section { display: grid; gap: var(--space-2); }
.doc h2 { font-size: var(--text-lg); color: var(--color-foreground); }
</style>
