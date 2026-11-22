// 結果の演出の選び方を端末に覚えておく（回す画面どうしで同じ値）
import { ref, watch } from 'vue'
import { loadReveal, saveReveal } from '../domain/reveal.ts'

const style = ref(loadReveal(localStorage))
watch(style, (v) => saveReveal(localStorage, v))
export const useReveal = () => style
