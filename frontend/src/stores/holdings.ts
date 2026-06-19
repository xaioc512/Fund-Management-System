import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { getHoldingsSummary } from '@/api/holdings'
import type { HoldingSummary } from '@/types'

export const useHoldingsStore = defineStore('holdings', () => {
  const summary = ref<HoldingSummary | null>(null)
  const loading = ref(false)

  const totalAssets = computed(() => summary.value?.total_assets ?? 0)
  const totalPL = computed(() => summary.value?.total_pl ?? 0)
  const todayPL = computed(() => summary.value?.today_pl ?? 0)

  async function fetchSummary() {
    loading.value = true
    try {
      const res = await getHoldingsSummary()
      summary.value = res.data.data
    } finally {
      loading.value = false
    }
  }

  return { summary, loading, totalAssets, totalPL, todayPL, fetchSummary }
})
