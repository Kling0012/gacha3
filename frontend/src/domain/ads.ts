// 広告の枠を出すか。配信コード（VITE_AD_CLIENT）が無い間は本番で空の枠を出さない。デモ（mock）は置き場が分かるように出す。
export const adsEnabled = (env: { VITE_AD_CLIENT?: string; VITE_API?: string }) => !!env.VITE_AD_CLIENT?.trim() || env.VITE_API === 'mock'

// 読み込み中の枠を止めるか。配信者のプランが分かるまで（info が無い間）と、広告を出さないページ（ads: false）は出さない。
// 有料プランの「広告非表示」を読み込み中も守るため（#309）。ads の欄を返さない古い API・デモは今まで通り出す。
export const waitAdOff = (info: { ads?: boolean } | null | undefined) => !info || info.ads === false
