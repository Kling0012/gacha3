import axios from 'axios'
import apiClient from './client'
import type { File as FileType, FileListParams, FileListResponse, ChunkedUploadSession } from '@/types'

const CHUNK_CONCURRENCY = 3
const CHUNK_ATTEMPTS = 4

export interface UploadOptions {
  onProgress?: (loaded: number, total: number) => void
  signal?: AbortSignal
}

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

// Network errors and 5xx/429 are worth retrying; 4xx means the request itself is wrong.
function isRetryable(e: unknown): boolean {
  if (axios.isCancel(e)) return false
  const status = axios.isAxiosError(e) ? e.response?.status : undefined
  return status === undefined || status >= 500 || status === 429
}

export const filesApi = {
  async list(projectId: number, params?: FileListParams): Promise<FileListResponse> {
    const response = await apiClient.get<FileListResponse>(`/projects/${projectId}/files`, { params })
    return response.data
  },

  async listAll(projectId: number, params?: Omit<FileListParams, 'page' | 'page_size'>): Promise<FileType[]> {
    const allItems: FileType[] = []
    let page = 1
    let pages = 1

    do {
      const response = await this.list(projectId, { ...params, page, page_size: 200 })
      allItems.push(...response.items)
      pages = response.pages
      page += 1
    } while (pages > 0 && page <= pages)

    return allItems
  },

  /**
   * Upload a file in chunks so each request stays under the Cloudflare proxy's
   * 100MB body limit. Failed chunks are retried; already received chunks are not resent.
   */
  async upload(
    projectId: number,
    file: File,
    stockQuantity?: number | null,
    options: UploadOptions = {},
  ): Promise<FileType> {
    const { onProgress, signal } = options
    const { data: session } = await apiClient.post<ChunkedUploadSession>(
      `/projects/${projectId}/files/uploads`,
      {
        filename: file.name,
        size: file.size,
        content_type: file.type || null,
        stock_quantity: stockQuantity ?? null,
      },
      { signal },
    )

    const chunkBytes = (index: number) =>
      Math.min(session.chunk_size, file.size - index * session.chunk_size)
    const loadedByChunk = new Map<number, number>()
    for (const index of session.received) loadedByChunk.set(index, chunkBytes(index))
    const report = () => {
      let loaded = 0
      for (const bytes of loadedByChunk.values()) loaded += bytes
      onProgress?.(loaded, file.size)
    }
    report()

    const pending: number[] = []
    for (let i = 0; i < session.total_chunks; i++) {
      if (!loadedByChunk.has(i)) pending.push(i)
    }

    const sendChunk = async (index: number) => {
      const start = index * session.chunk_size
      const blob = file.slice(start, start + chunkBytes(index))
      for (let attempt = 1; ; attempt++) {
        try {
          await apiClient.put(`/uploads/${session.upload_id}/chunks/${index}`, blob, {
            headers: { 'Content-Type': 'application/octet-stream' },
            signal,
            onUploadProgress: (event) => {
              loadedByChunk.set(index, event.loaded)
              report()
            },
          })
          loadedByChunk.set(index, blob.size)
          report()
          return
        } catch (e) {
          loadedByChunk.delete(index)
          report()
          if (signal?.aborted || attempt >= CHUNK_ATTEMPTS || !isRetryable(e)) throw e
          await sleep(1000 * 2 ** (attempt - 1))
        }
      }
    }

    try {
      const workers = Array.from({ length: Math.min(CHUNK_CONCURRENCY, pending.length) }, async () => {
        for (let index = pending.shift(); index !== undefined; index = pending.shift()) {
          await sendChunk(index)
        }
      })
      await Promise.all(workers)
      const response = await apiClient.post<FileType>(
        `/uploads/${session.upload_id}/complete`,
        undefined,
        { signal },
      )
      return response.data
    } catch (e) {
      pending.length = 0
      await apiClient.delete(`/uploads/${session.upload_id}`).catch(() => undefined)
      throw e
    }
  },

  async createTextEntry(
    projectId: number,
    label: string,
    content: string,
    stockQuantity?: number | null,
  ): Promise<FileType> {
    const response = await apiClient.post<FileType>(
      `/projects/${projectId}/files/text`,
      { label, content, stock_quantity: stockQuantity ?? null }
    )
    return response.data
  },

  async rename(projectId: number, fileId: number, originalName: string): Promise<FileType> {
    const response = await apiClient.patch<FileType>(
      `/projects/${projectId}/files/${fileId}`,
      { original_name: originalName }
    )
    return response.data
  },

  async updateStock(projectId: number, fileId: number, stockQuantity: number | null): Promise<FileType> {
    const response = await apiClient.patch<FileType>(
      `/projects/${projectId}/files/${fileId}/stock`,
      { stock_quantity: stockQuantity }
    )
    return response.data
  },

  async delete(projectId: number, fileId: number): Promise<void> {
    await apiClient.delete(`/projects/${projectId}/files/${fileId}`)
  },
}
