// frontend/node_modules が無い入れ物でも、NODE_PATH にある vue を ESM から引けるようにする。
import { existsSync } from 'node:fs'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'

function vueUrl() {
  for (const dir of (process.env.NODE_PATH ?? '').split(':')) {
    if (!dir) continue
    const p = join(dir, 'vue', 'index.mjs')
    if (existsSync(p)) return pathToFileURL(p).href
  }
  throw new Error('vue が見つかりません（NODE_PATH に node_modules を入れてください）')
}

export async function resolve(specifier, context, nextResolve) {
  if (specifier === 'vue') return { url: vueUrl(), shortCircuit: true, format: 'module' }
  return nextResolve(specifier, context)
}
