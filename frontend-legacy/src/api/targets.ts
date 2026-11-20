import apiClient from './client'
import type { Target, TargetCreate, TargetUpdate, TargetListResponse, TargetDLPage, GachaHistoryResponse } from '@/types'

export const targetsApi = {
  // Get all targets for a project
  async list(projectId: number, includeArchived = false): Promise<TargetListResponse> {
    const response = await apiClient.get(`/projects/${projectId}/targets`, {
      params: { include_archived: includeArchived }
    })
    return response.data
  },

  // Create a new target
  async create(projectId: number, data: TargetCreate): Promise<Target> {
    const response = await apiClient.post(`/projects/${projectId}/targets`, data)
    return response.data
  },

  // Update target name
  async update(projectId: number, targetId: number, data: TargetUpdate): Promise<Target> {
    const response = await apiClient.patch(`/projects/${projectId}/targets/${targetId}`, data)
    return response.data
  },

  // Archive (soft delete) a target
  async archive(projectId: number, targetId: number): Promise<{ message: string; archived_name: string }> {
    const response = await apiClient.delete(`/projects/${projectId}/targets/${targetId}`)
    return response.data
  },

  // Rotate download token
  async rotateToken(projectId: number, targetId: number): Promise<Target> {
    const response = await apiClient.post(`/projects/${projectId}/targets/${targetId}/rotate-token`)
    return response.data
  },

  // Get target's download page (public, no auth)
  async getDLPage(dlToken: string): Promise<TargetDLPage> {
    const response = await apiClient.get(`/dl/${dlToken}`)
    return response.data
  },

  // Get download info
  async getDownloadInfo(dlToken: string): Promise<{
    target_name: string
    is_archived: boolean
    file_count: number
    files: Array<{ id: number; original_name: string; file_size: number }>
  }> {
    const response = await apiClient.get(`/download/${dlToken}/info`)
    return response.data
  },

  // Get download URL (optionally filtered by gacha set)
  getDownloadUrl(dlToken: string, gachaSetId?: number): string {
    const base = `/api/download/${dlToken}`
    return gachaSetId != null ? `${base}?gacha_set_id=${gachaSetId}` : base
  },

  // Get gacha history for a target (public, no auth)
  async getGachaHistory(dlToken: string): Promise<GachaHistoryResponse> {
    const response = await apiClient.get(`/download/${dlToken}/gacha-history`)
    return response.data
  },

  // Add a common file to target
  async addCommonFile(projectId: number, targetId: number, fileId: number): Promise<Target> {
    const response = await apiClient.post(`/projects/${projectId}/targets/${targetId}/common-files`, { file_id: fileId })
    return response.data
  },

  // Remove a common file from target
  async removeCommonFile(projectId: number, targetId: number, fileId: number): Promise<Target> {
    const response = await apiClient.delete(`/projects/${projectId}/targets/${targetId}/common-files`, { data: { file_id: fileId } })
    return response.data
  }
}
