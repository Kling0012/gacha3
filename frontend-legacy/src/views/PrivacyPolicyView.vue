<template>
  <main class="min-h-screen bg-slate-50 px-4 py-12 text-slate-700 dark:bg-slate-900 dark:text-slate-300">
    <article class="mx-auto max-w-3xl rounded-2xl bg-white p-6 shadow-sm sm:p-10 dark:bg-slate-800">
      <router-link
        to="/"
        class="text-sm font-medium text-indigo-600 hover:text-indigo-700 dark:text-indigo-400 dark:hover:text-indigo-300"
      >
        ← ガチャボックスへ戻る
      </router-link>

      <h1 class="mt-6 text-3xl font-bold text-slate-900 dark:text-slate-100">
        プライバシーポリシー
      </h1>
      <p class="mt-2 text-sm text-slate-500 dark:text-slate-400">最終更新日: 2026年9月6日</p>

      <div class="mt-8 space-y-8 leading-7">
        <section>
          <h2 class="text-xl font-semibold text-slate-900 dark:text-slate-100">1. 適用範囲</h2>
          <p class="mt-2">
            本ポリシーは、ガチャボックスおよびその運用バックアップ機能（以下「本サービス」）における情報の取り扱いに適用されます。
          </p>
        </section>

        <section>
          <h2 class="text-xl font-semibold text-slate-900 dark:text-slate-100">2. Google Driveで取り扱う情報</h2>
          <p class="mt-2">
            本サービスは、障害復旧を目的として、暗号化したデータベースバックアップ、暗号化したアップロードファイルのバックアップ、および整合性確認用のハッシュ情報をGoogle Driveへ保存します。
          </p>
          <p class="mt-2">
            Google Driveへのアクセスには、アプリ自身が作成したファイルのみを作成・参照・更新できる限定権限を使用し、それ以外のDriveファイルを収集しません。
          </p>
        </section>

        <section>
          <h2 class="text-xl font-semibold text-slate-900 dark:text-slate-100">3. 利用目的</h2>
          <p class="mt-2">
            取得した権限と情報は、バックアップの保存、完全性確認、障害時の復元、およびバックアップ運用の保守にのみ使用します。
          </p>
        </section>

        <section>
          <h2 class="text-xl font-semibold text-slate-900 dark:text-slate-100">4. 保存と安全管理</h2>
          <p class="mt-2">
            バックアップはGoogle Driveへの送信前に暗号化します。Google Drive上の内容を復号して整合性を確認できた場合に限り、所定期間を経過したローカルバックアップを削除します。認証情報はアクセスを制限したサーバー領域で管理します。
          </p>
        </section>

        <section>
          <h2 class="text-xl font-semibold text-slate-900 dark:text-slate-100">5. 第三者提供</h2>
          <p class="mt-2">
            法令に基づく場合を除き、取り扱う情報を販売または第三者へ提供しません。バックアップ保存先としてGoogle Driveを利用するため、Googleの規約およびプライバシーポリシーが適用されます。
          </p>
        </section>

        <section>
          <h2 class="text-xl font-semibold text-slate-900 dark:text-slate-100">6. 保存期間と削除</h2>
          <p class="mt-2">
            Google Drive上のバックアップは、障害復旧に必要な期間または保存容量の範囲内で保持し、運用上不要となったものを削除します。Googleアカウントの権限設定から本サービスのアクセス権を取り消すこともできます。
          </p>
        </section>

        <section>
          <h2 class="text-xl font-semibold text-slate-900 dark:text-slate-100">7. お問い合わせ</h2>
          <p class="mt-2">
            本ポリシーおよび情報の取り扱いに関するお問い合わせは、OAuth同意画面に記載されたサポート窓口または本サービスの管理者へご連絡ください。
          </p>
        </section>

        <section>
          <h2 class="text-xl font-semibold text-slate-900 dark:text-slate-100">8. 改定</h2>
          <p class="mt-2">
            運用内容や法令の変更に応じて本ポリシーを改定することがあります。重要な変更は、本ページ上で告知します。
          </p>
        </section>
      </div>
    </article>
  </main>
</template>
