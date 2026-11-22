// 回す画面の主ボタンの文（D16）。押すと何が起きるかを文で書く
export function drawLabel(newName: string, trial: boolean): string {
  if (!newName) return trial ? '試しで引く' : '引く'
  return trial ? '試しで引く（作らない）' : `「${newName}」を作って引く`
}
