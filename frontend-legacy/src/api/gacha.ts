import apiClient from './client'
import type {
  GachaSet,
  GachaSetListResponse,
  GachaSetCreate,
  GachaSetUpdate,
  GachaPrize,
  GachaPrizeCreate,
  GachaPrizeUpdate,
  GachaRollRequest,
  GachaRollResponse,
  AdminGachaHistorySet,
  PrizeTag,
  PrizeTagCreate,
  PrizeTagUpdate,
} from '@/types'

export const gachaApi = {
  // Gacha Sets
  async listSets(projectId: number): Promise<GachaSetListResponse> {
    const response = await apiClient.get<GachaSetListResponse>(
      `/projects/${projectId}/gacha-sets`
    )
    return response.data
  },

  async getSet(projectId: number, setId: number): Promise<GachaSet> {
    const response = await apiClient.get<GachaSet>(
      `/projects/${projectId}/gacha-sets/${setId}`
    )
    return response.data
  },

  async createSet(projectId: number, data: GachaSetCreate): Promise<GachaSet> {
    const response = await apiClient.post<GachaSet>(
      `/projects/${projectId}/gacha-sets`,
      data
    )
    return response.data
  },

  async updateSet(
    projectId: number,
    setId: number,
    data: GachaSetUpdate
  ): Promise<GachaSet> {
    const response = await apiClient.patch<GachaSet>(
      `/projects/${projectId}/gacha-sets/${setId}`,
      data
    )
    return response.data
  },

  async copySet(
    projectId: number,
    setId: number,
    data: { name: string; draw_mode: 'exhaustible_set' | 'exhaustible_target' | 'repeatable' }
  ): Promise<GachaSet> {
    const response = await apiClient.post<GachaSet>(
      `/projects/${projectId}/gacha-sets/${setId}/copy`,
      data
    )
    return response.data
  },

  async activateSet(projectId: number, setId: number): Promise<{ message: string; status: string }> {
    const response = await apiClient.post(
      `/projects/${projectId}/gacha-sets/${setId}/activate`
    )
    return response.data
  },

  async archiveSet(projectId: number, setId: number): Promise<{ message: string; status: string }> {
    const response = await apiClient.post(
      `/projects/${projectId}/gacha-sets/${setId}/archive`
    )
    return response.data
  },

  async getHistory(projectId: number): Promise<{ items: AdminGachaHistorySet[]; total: number }> {
    const response = await apiClient.get(`/projects/${projectId}/gacha-archive-history`)
    return response.data
  },

  async deleteSet(projectId: number, setId: number): Promise<void> {
    await apiClient.delete(`/projects/${projectId}/gacha-sets/${setId}`)
  },

  // Prizes
  async addPrize(
    projectId: number,
    setId: number,
    data: GachaPrizeCreate
  ): Promise<GachaPrize> {
    const response = await apiClient.post<GachaPrize>(
      `/projects/${projectId}/gacha-sets/${setId}/prizes`,
      data
    )
    return response.data
  },

  async removePrize(projectId: number, setId: number, prizeId: number): Promise<void> {
    await apiClient.delete(
      `/projects/${projectId}/gacha-sets/${setId}/prizes/${prizeId}`
    )
  },

  async updatePrize(
    projectId: number,
    setId: number,
    prizeId: number,
    data: GachaPrizeUpdate
  ): Promise<GachaPrize> {
    const response = await apiClient.patch<GachaPrize>(
      `/projects/${projectId}/gacha-sets/${setId}/prizes/${prizeId}`,
      data
    )
    return response.data
  },

  async validateProbability(
    projectId: number,
    setId: number
  ): Promise<{
    is_valid: boolean
    errors: string[]
    warnings: string[]
    total_probability: number
    prize_probabilities: Record<number, number>
  }> {
    const response = await apiClient.get(
      `/projects/${projectId}/gacha-sets/${setId}/validate-probability`
    )
    return response.data
  },

  // Roll (target-based)
  async roll(
    projectId: number,
    setId: number,
    data: GachaRollRequest
  ): Promise<GachaRollResponse> {
    const response = await apiClient.post<GachaRollResponse>(
      `/projects/${projectId}/gacha-sets/${setId}/roll`,
      data
    )
    return response.data
  },

  // Test Roll (no DB save)
  async testRoll(
    projectId: number,
    setId: number,
    data: GachaRollRequest
  ): Promise<GachaRollResponse> {
    const response = await apiClient.post<GachaRollResponse>(
      `/projects/${projectId}/gacha-sets/${setId}/test-roll`,
      data
    )
    return response.data
  },

  // Prize Tags
  async listTags(projectId: number): Promise<PrizeTag[]> {
    const response = await apiClient.get<{ items: PrizeTag[]; total: number }>(
      `/projects/${projectId}/tags`
    )
    return response.data.items
  },

  async createTag(projectId: number, data: PrizeTagCreate): Promise<PrizeTag> {
    const response = await apiClient.post<PrizeTag>(
      `/projects/${projectId}/tags`,
      data
    )
    return response.data
  },

  async updateTag(projectId: number, tagId: number, data: PrizeTagUpdate): Promise<PrizeTag> {
    const response = await apiClient.patch<PrizeTag>(
      `/projects/${projectId}/tags/${tagId}`,
      data
    )
    return response.data
  },

  async deleteTag(projectId: number, tagId: number): Promise<void> {
    await apiClient.delete(`/projects/${projectId}/tags/${tagId}`)
  },

  async initDefaultTags(projectId: number): Promise<PrizeTag[]> {
    const response = await apiClient.post<{ items: PrizeTag[]; total: number }>(
      `/projects/${projectId}/tags/init-defaults`
    )
    return response.data.items
  },

  // Target gacha summary
  async getTargetSummary(
    projectId: number,
    targetId: number,
    gachaSetId?: number
  ): Promise<{
    total_rolls: number
    wins: number
    loses: number
    file_ids: number[]
    rolls: Array<{
      roll_number: number
      prize_name: string
      is_lose: boolean
      file_id: number | null
    }>
  }> {
    const params = gachaSetId ? { gacha_set_id: gachaSetId } : {}
    const response = await apiClient.get(
      `/projects/${projectId}/targets/${targetId}/gacha-summary`,
      { params }
    )
    return response.data
  },
}
