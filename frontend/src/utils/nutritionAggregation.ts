import { nutrientKeys } from '../nutrition/types.ts'
import type { Meal, Nutrient, Nutrition } from '../nutrition/types.ts'

export function localDayBounds(date: Date): { start: Date; end: Date } {
  const start = new Date(date)
  start.setHours(0, 0, 0, 0)
  const end = new Date(start)
  end.setDate(end.getDate() + 1)
  end.setHours(0, 0, 0, 0)
  return { start, end }
}

export function mealsOnLocalDate(meals: readonly Meal[], date: Date): Meal[] {
  const { start, end } = localDayBounds(date)
  return meals.filter(meal => {
    const timestamp = Date.parse(meal.consumedAt)
    return timestamp >= start.getTime() && timestamp < end.getTime()
  })
}

function sumNutrition(values: readonly Nutrition[]): Nutrition {
  const total = { kcal: 0, proteinG: 0, carbsG: 0, fatG: 0 }
  for (const value of values) {
    for (const key of nutrientKeys) total[key] += value[key]
  }
  return total
}

export function mealNutrition(meal: Meal): Nutrition {
  return meal.totals ?? sumNutrition(meal.items.map(item => item.nutrition))
}

export function aggregateMeals(meals: readonly Meal[]): Nutrition {
  return sumNutrition(meals.map(mealNutrition))
}

export function nutrientProgress(consumed: number, target: number) {
  const percentage = target > 0 ? consumed / target * 100 : null
  return {
    remaining: Math.max(0, target - consumed),
    over: Math.max(0, consumed - target),
    percentage,
    fillPercentage: percentage === null ? 0 : Math.min(100, percentage),
  }
}

export function formatNutrient(value: number, nutrient: Nutrient, locale?: string): string {
  const formatted = new Intl.NumberFormat(locale, {
    maximumFractionDigits: nutrient === 'kcal' ? 0 : 1,
  }).format(value)
  return `${formatted} ${nutrient === 'kcal' ? 'kcal' : 'g'}`
}
