// 回す画面の主ボタンの文（D16）。押すと何が起きるかを文で書く
export function drawLabel(newName: string, trial: boolean): string {
  if (!newName) return trial ? 'テスト抽選' : '抽選する'
  return trial ? '追加せずにテスト抽選' : `「${newName}」を追加して抽選`
}
