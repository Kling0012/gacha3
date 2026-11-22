// 見せる用の版（pon.klinglab.app、2026-11-22 利用者）。ホームとガイドだけで、API・ログイン・DB を呼ばない。
// `npm run build:pon` のときだけ true（vite.config.ts の define）。普段の build・Dev では false。
export const isSite = import.meta.env.VITE_SITE === 'pon'
