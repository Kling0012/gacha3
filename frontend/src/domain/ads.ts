// 広告の枠を出すか。配信コード（VITE_AD_CLIENT）が無い間は本番で空の枠を出さない。デモ（mock）は置き場が分かるように出す。
export const adsEnabled = (env: { VITE_AD_CLIENT?: string; VITE_API?: string }) => !!env.VITE_AD_CLIENT?.trim() || env.VITE_API === 'mock'
