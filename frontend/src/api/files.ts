import axios from 'axios'
import apiClient from './client'
import type { File as FileType, FileListParams, FileListResponse, UploadEndpoint } from '@/types'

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

  async upload(projectId: number, file: File, stockQuantity?: number | null): Promise<FileType> {
    const formData = new FormData()
    formData.append('file', file)
    if (stockQuantity !== undefined && stockQuantity !== null) {
      formData.append('stock_quantity', String(stockQuantity))
    }

    // If an upload URL has been issued, upload directly to that host (bypassing the CF proxy's
    // 100MB limit); if not issued (null), upload same-origin as before
    const { data: endpoint } = await apiClient.get<UploadEndpoint>('/uploads/endpoint')
    const client = endpoint.base_url
      ? axios.create({ baseURL: `${endpoint.base_url}/api`, withCredentials: false })
      : apiClient
    const headers: Record<string, string> = { 'Content-Type': 'multipart/form-data' }
    if (endpoint.token) headers.Authorization = `Bearer ${endpoint.token}`

    const response = await client.post<FileType>(
      `/projects/${projectId}/files/upload`,
      formData,
      { headers }
    )
    return response.data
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
