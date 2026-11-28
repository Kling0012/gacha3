// 招待コードとチケット（プランと、招待とチケットのページで使う）。使用後の 1 行・上限の判定は domain/plan.ts（#362 の決まり）
import { computed, ref } from 'vue'
import { ApiError } from '../../api/index.ts'
import { paid, type InviteCode, type Ticket } from '../../api/paid.ts'
import { inviteFull, ticketUsedMessage } from '../../domain/plan.ts'
import { features, featuresLoaded } from '../../store/features.ts'
import { toast } from '../../toast.ts'

export function useTickets(reload: () => Promise<void>) {
  const invite = ref<InviteCode | null>(null)
  const tickets = ref<Ticket[]>([])
  const days = ref(14)
  // 付与の直後のチケット: 「今すぐ使用」を 1 回だけ出す
  const justGranted = ref<number | null>(null)
  const busy = ref(false)
  const unused = computed(() => tickets.value.filter((t) => !t.used_at))
  const full = computed(() => inviteFull(invite.value))

  async function loadTickets() {
    // 招待とチケットの API は BILLING_ENABLED の設置だけ（無い設置は 404）
    await featuresLoaded
    if (!features.value.billing) return
    const [i, t] = await Promise.all([paid.inviteCode(), paid.tickets()])
    invite.value = i; tickets.value = t.tickets; days.value = t.days
  }
  async function run<T>(fn: () => Promise<T>): Promise<T | undefined> {
    busy.value = true
    try { return await fn() } finally { busy.value = false }
  }
  async function use(id?: number) {
    try {
      const r = await run(() => paid.useTicket(id))
      if (r?.used) { justGranted.value = null; toast(ticketUsedMessage(r, days.value)); await reload() }
    } catch (e) { toast(e instanceof ApiError ? e.message : '使用できませんでした') }
  }
  return { invite, tickets, days, justGranted, busy, unused, full, loadTickets, run, use }
}
