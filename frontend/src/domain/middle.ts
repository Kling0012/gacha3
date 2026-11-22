// ファイル名は真ん中を省く（末尾で違いが出るので、拡張子と末尾を残す）。8918 の skill 版・break-ui
export function middleName(name: string, max = 28): string {
  const chars = [...name]
  if (chars.length <= max) return name
  const dot = name.lastIndexOf('.')
  const ext = dot > 0 && name.length - dot <= 8 ? [...name.slice(dot)] : []
  const body = chars.slice(0, chars.length - ext.length)
  const room = max - ext.length - 1
  const head = Math.ceil(room * 0.6), tail = room - head
  return [...body.slice(0, head), '…', ...body.slice(body.length - tail), ...ext].join('')
}
