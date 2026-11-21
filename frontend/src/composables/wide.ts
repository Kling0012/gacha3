import { onBeforeUnmount, ref } from 'vue'

/** PC の幅（1024px 以上）か。表・上の道具の帯・下の状態の帯はこの時だけ（設計案 6 章）。 */
export function useWide() {
  const mq = window.matchMedia('(min-width: 1024px)')
  const wide = ref(mq.matches)
  const on = (e: MediaQueryListEvent) => (wide.value = e.matches)
  mq.addEventListener('change', on)
  onBeforeUnmount(() => mq.removeEventListener('change', on))
  return wide
}
