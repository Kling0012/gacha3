# ガチャボックス デザインの土台（ui-ux-pro-max 版）

ui-ux-pro-max（v2.15.0、ローカルの CSV 検索）で選んだ。条件: IRIAM ライバー向けのガチャ、スマホ優先、配信中に片手で使う、説明は削る（Linear / Apple Notes の完成度）。

## 検索と選んだ物
| 項目 | 検索 | 結果 | 採用 | 理由 |
|---|---|---|---|---|
| スタイル | `--design-system "live streaming creator gacha tool mobile minimal"`、言い換え `"social media app creator tool minimal mobile"`（variance 2〜3・motion 3・density 5） | 2 回とも Minimalism & Swiss Style | 採用 | 道具の画面で、装飾より情報。2 回の言い換えで一致 |
| 配色 | 1 回目は「AI purple + cyan」（製品の当てが外れた）。`--domain product "live streaming entertainment utility"` → Social Media App、`--domain color` → rose `#E11D48` + engagement blue `#2563EB` | Social Media | 採用（2 つ足した） | 配信・ファンの文脈に合う。`#E11D48` は背景 `#FFF1F2` の上の文字だと 4.28:1 で足りないので、文字用の `--color-primary-text #BE123C`（5.72）と入力欄の縁 `--color-input #A8718A`（3.89、非文字 3:1 以上）を足した。暗い配色は検索結果に無いので、同じ色相で作って全部の組を計算（文字 8.6〜16:1） |
| 字 | 推奨は Inter + Playfair Display（serif）。`--domain typography "japanese sans readable"` → Noto Sans JP | 数字と英字は Inter、和文は端末の字 | 一部採用 | Playfair は和文に効かず、Japanese の和文 Web フォントは数 MB で LCP を落とす。Inter はラテン文字だけ 48KB を自前で置き、`font-display: optional` で行のずれ（CLS）を出さない。pt・連数は等幅数字（number-tabular） |
| 余白 | density 5 | 4/8/12/16/24/32/48/64 | 採用 | spacing-scale |
| 動き | motion 3（Subtle） | 押す 100ms・入り 200ms 減速・出 140ms 加速・結果は 1 件ごと 40ms ずらす | 採用（GSAP は入れない） | exit-faster-than-enter、stagger-sequence、motion-meaning（引いた結果が順に出る）。CSS だけで足りるので GSAP の 70KB は入れない。reduced-motion で止める |

## 画面の決まり（quick-reference から）
- 主な操作は 1 画面に 1 つ、親指の届く下の帯に置く（primary-action、fixed-element-offset）。回す画面の「引く」と換算の表示、受け取りページの「まとめて保存」。
- 押せる物は 48px（touch-target-size、iOS 44pt と Android 48dp の大きい方）。押した時は色だけ変え、大きさは変えない（Stable Interaction States）。
- 上の階層だけ下のタブ（ガチャ・自分の景品の 2 つ、字と絵の両方）。深い画面は戻るで上がる（bottom-nav-top-level）。
- 画面が変わったら見出しに読み上げの位置を移す（focus-on-route-change）。本文へ飛ぶリンク（skip-links）。
- 入力の見出しは常に見せる。誤りは欄のすぐ下に、aria-describedby でつなぐ（input-labels、error-placement）。パスワードの表示切り替え（password-toggle）。
- 絵は 1 系統（Lucide の線画、太さ 2）。絵文字を絵に使わない。等級は色と名前と形を並べる（color-not-only）。
- 色は画面の中で生の値を書かず、`src/style.css` の `--color-*` だけ。
