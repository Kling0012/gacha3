import apiClient from './client'
import type { Project, ProjectListResponse, GachaHistoryResponse, GachaSetFilterItem, TargetFilterItem } from '@/types'

export const projectsApi = {
  async list(params?: { page?: number; page_size?: number; search?: string }): Promise<ProjectListResponse> {
    const response = await apiClient.get<ProjectListResponse>('/projects', { params })
    return response.data
  },

  async get(id: number): Promise<Project> {
    const response = await apiClient.get<Project>(`/projects/${id}`)
    return response.data
  },

  async create(data: {
    name: string
    description?: string
    is_public?: boolean
    password?: string
    allow_search?: boolean
  }): Promise<Project> {
    const response = await apiClient.post<Project>('/projects', data)
    return response.data
  },

  async update(
    id: number,
    data: {
      name?: string
      description?: string
      is_public?: boolean
      password?: string
      allow_search?: boolean
    }
  ): Promise<Project> {
    const response = await apiClient.patch<Project>(`/projects/${id}`, data)
    return response.data
  },

  async archive(id: number): Promise<{ message: string; status: string }> {
    const response = await apiClient.post(`/projects/${id}/archive`)
    return response.data
  },

  async delete(id: number): Promise<void> {
    await apiClient.delete(`/projects/${id}`)
  },

  async getMyProjects(): Promise<{ projects: Project[] }> {
    const response = await apiClient.get<{ projects: Project[] }>('/projects/user/my-projects')
    return response.data
  },

  // Gacha History APIs (for public project viewing)
  async getGachaHistory(
    projectId: number,
    params?: {
      target_id?: number
      gacha_set_id?: number
      target_name?: string
      page?: number
      page_size?: number
    }
  ): Promise<GachaHistoryResponse> {
    const response = await apiClient.get<GachaHistoryResponse>(
      `/projects/${projectId}/gacha-history`,
      { params }
    )
    return response.data
  },

  async getGachaSetsForFilter(projectId: number): Promise<{ items: GachaSetFilterItem[] }> {
    const response = await apiClient.get<{ items: GachaSetFilterItem[] }>(
      `/projects/${projectId}/gacha-history/gacha-sets`
    )
    return response.data
  },

  async getTargetsForFilter(projectId: number): Promise<{ items: TargetFilterItem[] }> {
    const response = await apiClient.get<{ items: TargetFilterItem[] }>(
      `/projects/${projectId}/gacha-history/targets`
    )
    return response.data
  },
}
