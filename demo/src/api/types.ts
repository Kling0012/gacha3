import type { Workspace } from '../domain/types.ts'

export interface AuthUser { id: number; email: string; username: string | null }

export interface ReceivePrize { id: string; name: string; tag: string | null; color: string | null; kind?: 'image' | 'voice' | 'text' }
export interface ReceiveInfo {
  project_name: string
  streamer_name: string | null
  target_name: string
  prizes: ReceivePrize[]
}

export interface MyLink {
  id: number
  project_name: string
  streamer_name: string | null
  target_name: string
  file_count: number | null
  dl_url: string | null
  status: 'ok' | 'rotated' | 'archived'
}

export interface Api {
  registration(): Promise<{ open: boolean }>
  register(body: { email: string; password: string; username?: string }): Promise<AuthUser>
  login(body: { email: string; password: string }): Promise<AuthUser>
  logout(): Promise<void>
  me(): Promise<AuthUser | null>
  importLocal(ws: Workspace): Promise<{ project_id: number; gacha_set_ids: Record<string, number>; target_ids: Record<string, number> }>
  /** 回した結果を受け取りリンクにする（本物は roll の応答の dl_url）。 */
  publishDraw(ws: Workspace, gachaId: string, listenerId: string): Promise<{ dl_url: string; token: string }>
  downloadInfo(token: string): Promise<ReceiveInfo>
  openedAt(listenerId: string): string | null
  addMyLink(link: string): Promise<MyLink>
  myLinks(): Promise<MyLink[]>
  removeMyLink(id: number): Promise<void>
}

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message) }
}

