// 回す画面で引けなかったとき（#120）: 配ポスを付けて 409 なら、その人は配ポスを使い終わっている → 配ポスを外して理由を出す
export function afterRollError(status: number, haipos: boolean, message: string): { dropHaipos: boolean; text: string } {
  if (status === 409 && haipos) return { dropHaipos: true, text: `${message}。配ポスを外しました` }
  return { dropHaipos: false, text: message }
}
