export function resolve(specifier, context, nextResolve) {
  if (specifier === 'vue') {
    return { shortCircuit: true, url: 'file:///gacha3-vue-stub.mjs' }
  }
  return nextResolve(specifier, context)
}

export function load(url, context, nextLoad) {
  if (url === 'file:///gacha3-vue-stub.mjs') {
    const source = [
      'export function reactive(value) { return value }',
      'export function ref(value) { return { value } }',
      'export function watch() { return () => {} }',
    ].join('\n')
    return { format: 'module', shortCircuit: true, source }
  }
  return nextLoad(url, context)
}
