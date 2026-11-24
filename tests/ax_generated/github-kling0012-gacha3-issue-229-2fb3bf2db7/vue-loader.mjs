import { pathToFileURL } from 'node:url'
import { createRequire } from 'node:module'

const require = createRequire(pathToFileURL(process.env.GACHA3_FRONTEND_ROOT ?? '/work/frontend/').href)
const vueUrl = pathToFileURL(require.resolve('vue')).href

export async function resolve(specifier, context, nextResolve) {
  if (specifier === 'vue') return { url: vueUrl, shortCircuit: true }
  return nextResolve(specifier, context)
}
