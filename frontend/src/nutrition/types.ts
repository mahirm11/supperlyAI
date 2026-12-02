export interface Nutrition {
  kcal: number
  proteinG: number
  carbsG: number
  fatG: number
}

export interface NutritionProfile {
  ageYears?: number | null
  heightCm?: number | null
  weightKg?: number | null
  activity?: 'light' | 'moderate' | 'vigorous' | null
  goal?: 'lose' | 'maintain' | 'gain' | null
  equationSex?: 'male' | 'female' | null
}

export interface MealItem {
  id: string
  name: string
  nutrition: Nutrition
}

export interface Meal {
  id: string
  userId: string
  consumedAt: string
  items: readonly MealItem[]
  totals?: Nutrition | null
}

export const nutrientKeys = ['kcal', 'proteinG', 'carbsG', 'fatG'] as const
export type Nutrient = (typeof nutrientKeys)[number]
