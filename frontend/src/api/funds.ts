import api from './index'
import type { APIResponse, Fund, FundDetail, PaginatedData } from '@/types'

export const getFunds = (params?: Record<string, any>) =>
  api.get<APIResponse<PaginatedData<Fund>>>('/funds', { params })

export const getFund = (code: string) =>
  api.get<APIResponse<FundDetail>>(`/funds/${code}`)
