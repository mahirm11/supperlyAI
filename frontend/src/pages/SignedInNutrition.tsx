import { useState } from 'react'
import { getSupabaseClient } from '../lib/supabaseClient.js'
import { createSupabaseNutritionServices } from '../services/supabaseNutrition.ts'
import { Dashboard } from './Dashboard.tsx'
import { Goals } from './Goals.tsx'

export function SignedInNutrition({ userId, view }: { userId: string; view: 'dashboard' | 'goals' }) {
  const [services] = useState(() => createSupabaseNutritionServices(getSupabaseClient(), userId))

  return view === 'goals'
    ? <Goals services={services} dashboardHref="?view=dashboard" />
    : <Dashboard services={services} goalsHref="?view=goals" profileHref="?view=profile" mealsAvailable={false} />
}
