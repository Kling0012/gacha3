// パスキーの登録とログイン（2026-11-24）。ブラウザの WebAuthn は @simplewebauthn/browser に任せる。
import { paid } from '../api/paid.ts'

export async function addPasskey() {
  const { startRegistration } = await import('@simplewebauthn/browser')
  const o = await paid.passkeyRegOptions()
  const cred = await startRegistration({ optionsJSON: o.options as Parameters<typeof startRegistration>[0]['optionsJSON'] })
  return paid.passkeyRegVerify(o.state, cred)
}

export async function loginWithPasskey() {
  const { startAuthentication } = await import('@simplewebauthn/browser')
  const o = await paid.passkeyLoginOptions()
  const cred = await startAuthentication({ optionsJSON: o.options as Parameters<typeof startAuthentication>[0]['optionsJSON'] })
  return (await paid.passkeyLoginVerify(o.state, cred)).user
}

/** ブラウザの取り消し（自分で閉じた）は知らせない */
export const cancelled = (e: unknown) => e instanceof Error && (e.name === 'NotAllowedError' || e.name === 'AbortError')
