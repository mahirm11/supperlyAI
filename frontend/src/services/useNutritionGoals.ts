import { useEffect, useState } from 'react'
import { estimateNutrition } from '../utils/nutritionCalculator.ts'
import type { NutritionServices, SavedGoals } from './nutrition.ts'
import type { Nutrition } from '../nutrition/types.ts'

type GoalState =
  | { status: 'loading' | 'error' }
  | { status: 'ready'; saved: SavedGoals | null; estimate: Nutrition | null }

export function useNutritionGoals(services: NutritionServices) {
  const [state, setState] = useState<GoalState>({ status: 'loading' })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let active = true
    async function load() {
      try {
        const saved = await services.readGoals()
        const profile = await services.readProfile().catch(() => null)
        const estimate = profile && estimateNutrition(profile)
        if (active) setState({ status: 'ready', saved, estimate: estimate?.ok ? estimate.targets : null })
      } catch {
        if (active) setState({ status: 'error' })
      }
    }
    void load()
    return () => { active = false }
  }, [services, attempt])

  function retry() {
    setState({ status: 'loading' })
    setAttempt(value => value + 1)
  }
  return { state, retry }
}
