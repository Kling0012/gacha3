import { reactive } from 'vue'

export type ConfirmTone = 'danger' | 'primary'

export interface ConfirmOptions {
  title: string
  message?: string
  confirmLabel: string
  cancelLabel?: string
  tone?: ConfirmTone
}

export interface ConfirmRequest {
  id: number
  title: string
  message: string
  confirmLabel: string
  cancelLabel: string
  tone: ConfirmTone
}

export const confirmState = reactive<{ current: ConfirmRequest | null }>({ current: null })

let seq = 0
let activeResolve: ((ok: boolean) => void) | null = null

export function confirm(options: ConfirmOptions): Promise<boolean> {
  if (confirmState.current !== null) return Promise.resolve(false)
  return new Promise<boolean>((resolve) => {
    activeResolve = resolve
    confirmState.current = {
      id: ++seq,
      title: options.title,
      message: options.message ?? '',
      confirmLabel: options.confirmLabel,
      cancelLabel: options.cancelLabel ?? 'キャンセル',
      tone: options.tone ?? 'primary',
    }
  })
}

export function resolveConfirm(ok: boolean) {
  const resolve = activeResolve
  activeResolve = null
  confirmState.current = null
  resolve?.(ok)
}

export function useConfirm() {
  return { confirm }
}
