import { ref, useId, type Ref } from 'vue'

export type HintIds = string | readonly (string | false | null | undefined)[]

export interface FieldErrorAttrs {
  'aria-invalid': 'true' | undefined
  'aria-describedby': string | undefined
}

export interface FormErrorState {
  readonly errorId: string
  readonly message: Ref<string>
  set(msg: string, targetFields?: readonly string[]): void
  clear(): void
  isInvalid(fieldKey?: string): boolean
  describedBy(fieldKey?: string, hintIds?: HintIds): string | undefined
  fieldAttrs(fieldKey?: string, hintIds?: HintIds): FieldErrorAttrs
}

function normalizeHintIds(hintIds?: HintIds): string[] {
  if (!hintIds) return []
  const raw = typeof hintIds === 'string' ? [hintIds] : hintIds
  const ids: string[] = []
  for (const item of raw) {
    if (!item) continue
    for (const token of item.trim().split(/\s+/)) {
      if (token && !ids.includes(token)) ids.push(token)
    }
  }
  return ids
}

export function useFormError(customId?: string): FormErrorState {
  const errorId = customId ?? useId()
  const message = ref('')
  // null while message is active means all fields are invalid; string[] targets specific fields
  const fields = ref<readonly string[] | null>(null)

  function set(msg: string, targetFields?: readonly string[]) {
    message.value = msg
    if (!msg) {
      fields.value = null
      return
    }
    fields.value = targetFields ? [...targetFields] : null
  }

  function clear() {
    message.value = ''
    fields.value = null
  }

  function isInvalid(fieldKey?: string): boolean {
    if (!message.value) return false
    if (fields.value === null) return true
    if (fieldKey == null) return fields.value.length > 0
    return fields.value.includes(fieldKey)
  }

  function describedBy(fieldKey?: string, hintIds?: HintIds): string | undefined {
    const ids = normalizeHintIds(hintIds)
    if (isInvalid(fieldKey) && errorId && !ids.includes(errorId)) {
      ids.push(errorId)
    }
    return ids.length ? ids.join(' ') : undefined
  }

  function fieldAttrs(fieldKey?: string, hintIds?: HintIds): FieldErrorAttrs {
    return {
      'aria-invalid': isInvalid(fieldKey) ? 'true' : undefined,
      'aria-describedby': describedBy(fieldKey, hintIds),
    }
  }

  return { errorId, message, set, clear, isInvalid, describedBy, fieldAttrs }
}
