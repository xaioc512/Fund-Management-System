import api from './index'
import type { APIResponse, UserProfile } from '@/types'

export const getProfile = () =>
  api.get<APIResponse<UserProfile>>('/profile')

export const updateProfile = (data: Partial<UserProfile>) =>
  api.put<APIResponse<UserProfile>>('/profile', data)

export const parseProfile = (text: string) =>
  api.post<APIResponse<UserProfile & { confidence_note: string }>>('/profile/parse', { text })
