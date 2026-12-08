import { nextTick, onBeforeUnmount, onMounted, reactive, watch, type ComponentPublicInstance, type Ref } from 'vue'

/** 1 行の横スクロール: 端の合図と、今の項目が見える位置への自動スクロール。setEl は `:ref` に渡す */
export function useHorizontalScroll<T extends HTMLElement>(active?: Ref<unknown>) {
  const s = reactive({ left: false, right: false, reveal: () => {} })
  let node: T | null = null
  let resize: ResizeObserver | undefined
  const CURRENT = '[aria-current="page"], [aria-current="true"], [aria-pressed="true"]'
  let currentW = 0

  function update() {
    if (!node) return
    s.left = node.scrollLeft > 1
    s.right = node.scrollLeft + node.clientWidth < node.scrollWidth - 1
  }
  // 今の項目の幅が変わった時（参加者詳細の件数が後から届いた時など）だけ、横だけ動かして見える範囲に戻す（縦には動かさない）。
  // 大きさの知らせは手で送っただけでも来るので、幅が同じなら手で送った位置を動かさない
  function keepCurrent() {
    const current = node?.querySelector<HTMLElement>(CURRENT)
    if (!node || !current) return
    const box = node.getBoundingClientRect(), r = current.getBoundingClientRect()
    if (Math.round(r.width) === currentW) return
    currentW = Math.round(r.width)
    if (r.right > box.right) node.scrollLeft += r.right - box.right
    else if (r.left < box.left) node.scrollLeft -= box.left - r.left
  }
  function setEl(n: Element | ComponentPublicInstance | null) {
    resize?.disconnect()
    node?.removeEventListener('scroll', update)
    node = n instanceof HTMLElement ? (n as T) : null
    if (!node) return
    node.addEventListener('scroll', update, { passive: true })
    resize = new ResizeObserver(() => { keepCurrent(); update() })
    resize.observe(node)
    for (const item of Array.from(node.children)) resize.observe(item)
    update()
  }
  s.reveal = () => {
    if (!node) return
    const current = node.querySelector<HTMLElement>(CURRENT)
    if (current) currentW = Math.round(current.getBoundingClientRect().width)
    current?.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
    update()
  }
  onMounted(() => void nextTick(s.reveal))
  onBeforeUnmount(() => { setEl(null) })
  if (active) watch(active, () => void nextTick(s.reveal))
  return { setEl, s }
}
