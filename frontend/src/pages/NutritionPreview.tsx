import { useState } from 'react'
import { Dashboard } from './Dashboard.tsx'
import { Goals } from './Goals.tsx'
import { createFictionalNutritionServices } from '../services/nutrition.ts'
import type { MealFixture } from '../services/nutrition.ts'

export function NutritionPreview() {
  const query = new URLSearchParams(window.location.search)
  const fixture = query.get('meals')
  const mealFixture: MealFixture = fixture === 'empty' || fixture === 'over' || fixture === 'error' ? fixture : 'sample'
  const [services] = useState(() => createFictionalNutritionServices({
    storage: {
      getItem: key => window.localStorage.getItem(key),
      setItem: (key, value) => window.localStorage.setItem(key, value),
    },
    mealFixture,
    missingProfile: query.get('profile') === 'missing',
    goalError: query.get('goals') === 'error',
  }))

  function href(view: 'dashboard' | 'goals') {
    const next = new URLSearchParams(query)
    next.set('view', view)
    return `?${next}`
  }

  return query.get('view') === 'goals'
    ? <Goals services={services} dashboardHref={href('dashboard')} fictional />
    : <Dashboard services={services} goalsHref={href('goals')} fictional />
}
