// 景品のまとめ貼り（役職ガチャ・#108）。1 行 1 つ。空行・前後の空白・同じ名前・もうある名前は除く。
export const PASTE_MAX = 200

export function parsePaste(text: string, existing: Iterable<string> = []): { names: string[]; over: number } {
  const seen = new Set([...existing].map((s) => s.trim()))
  const names: string[] = []
  for (const raw of text.split(/\r?\n/)) {
    const n = raw.replace(/^[\s・\-*•]+/, '').trim().slice(0, 80)
    if (!n || seen.has(n)) continue
    seen.add(n)
    names.push(n)
  }
  return { names: names.slice(0, PASTE_MAX), over: Math.max(0, names.length - PASTE_MAX) }
}
