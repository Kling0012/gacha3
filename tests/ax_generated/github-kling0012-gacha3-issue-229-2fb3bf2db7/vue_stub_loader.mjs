const vueSource = `
export const reactive = (value) => value
export const ref = (value) => ({ value })
export const watch = () => {}
`

export async function resolve(specifier, context, nextResolve) {
  if (specifier === 'vue') {
    return { url: 'data:text/javascript,gacha3-vue-stub', shortCircuit: true }
  }
  return nextResolve(specifier, context)
}

export async function load(url, context, nextLoad) {
  if (url === 'data:text/javascript,gacha3-vue-stub') {
    return { format: 'module', source: vueSource, shortCircuit: true }
  }
  return nextLoad(url, context)
}
