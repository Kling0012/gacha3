import { nextTick, reactive } from 'vue'

export type FieldErrors<K extends string = string> = Partial<Record<K, string>>
export type FieldRule = () => string | null | undefined

export interface FocusContainer {
  querySelector: (selector: string) => FocusableNode | null
}

export interface FocusableNode {
  focus: () => void
  matches?: (selector: string) => boolean
  querySelector?: (selector: string) => FocusableNode | null
}

const INVALID_SELECTOR = '[aria-invalid="true"]'
const FOCUSABLE_SELECTOR = 'input:not([disabled]), select:not([disabled]), textarea:not([disabled]), button:not([disabled]), [tabindex]:not([tabindex="-1"])'

export function useFieldValidation<K extends string = string>(
  formRef?: { value: FocusContainer | null | undefined },
) {
  const errors = reactive<Record<string, string>>({}) as FieldErrors<K>

  function clear(field: K) {
    delete errors[field]
  }

  function clearAll() {
    for (const key of Object.keys(errors) as K[]) {
      delete errors[key]
    }
  }

  function setError(field: K, message: string) {
    if (message) errors[field] = message
    else delete errors[field]
  }

  function setErrors(next: FieldErrors<K>) {
    clearAll()
    for (const [key, message] of Object.entries(next) as [K, string | undefined][]) {
      if (message) errors[key] = message
    }
  }

  function focusFirstInvalid(root?: FocusContainer | null): boolean {
    const container: FocusContainer | null =
      root ?? formRef?.value ?? (typeof document !== 'undefined' ? (document as unknown as FocusContainer) : null)
    if (!container) return false
    const el = container.querySelector(INVALID_SELECTOR)
    if (!el) return false
    const target =
      el.matches && !el.matches(FOCUSABLE_SELECTOR) && el.querySelector
        ? el.querySelector(FOCUSABLE_SELECTOR) ?? el
        : el
    target.focus()
    return true
  }

  function validate(rules: Partial<Record<K, FieldRule>>, root?: FocusContainer | null): boolean {
    const next: FieldErrors<K> = {}
    let valid = true
    for (const [key, rule] of Object.entries(rules) as [K, FieldRule | undefined][]) {
      if (!rule) continue
      const message = rule()
      if (message) {
        next[key] = message
        valid = false
      }
    }
    setErrors(next)
    if (!valid) {
      void nextTick(() => {
        focusFirstInvalid(root)
      })
    }
    return valid
  }

  function applyErrors(next: FieldErrors<K>, root?: FocusContainer | null): boolean {
    setErrors(next)
    const valid = Object.keys(errors).length === 0
    if (!valid) {
      void nextTick(() => {
        focusFirstInvalid(root)
      })
    }
    return valid
  }

  return {
    errors,
    clear,
    clearAll,
    setError,
    setErrors,
    validate,
    applyErrors,
    focusFirstInvalid,
  }
}
