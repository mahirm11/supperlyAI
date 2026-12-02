import type { Meal, Nutrition, NutritionProfile } from '../nutrition/types.ts'

export interface SavedGoals {
  targets: Nutrition
  origin: 'manual' | 'estimated'
}

export interface NutritionServices {
  readProfile(): Promise<NutritionProfile | null>
  readGoals(): Promise<SavedGoals | null>
  saveGoals(goals: SavedGoals): Promise<void>
  readMeals(start: Date, end: Date): Promise<readonly Meal[]>
  subscribeToMeals?(refresh: () => void): () => void
}

export type MealFixture = 'sample' | 'empty' | 'over' | 'error'

export function createFictionalNutritionServices(options: {
  storage: Pick<Storage, 'getItem' | 'setItem'>
  mealFixture?: MealFixture
  missingProfile?: boolean
  goalError?: boolean
}): NutritionServices {
  const key = 'supperly:nutrition:fictional-user'
  return {
    async readProfile() {
      return options.missingProfile ? null : {
        ageYears: 30, heightCm: 170, weightKg: 65,
        activity: 'light', goal: 'maintain', equationSex: 'female',
      }
    },
    async readGoals() {
      if (options.goalError) throw new Error('Fictional goal read failed')
      const saved = options.storage.getItem(key)
      return saved ? JSON.parse(saved) as SavedGoals : null
    },
    async saveGoals(goals) {
      options.storage.setItem(key, JSON.stringify(goals))
    },
    async readMeals(start, end) {
      if (options.mealFixture === 'error') throw new Error('Fictional meal read failed')
      if (options.mealFixture === 'empty') return []
      const meals: Meal[] = [
        {
          id: 'breakfast', userId: 'fictional-user',
          consumedAt: new Date(start.getTime() + 8 * 3_600_000).toISOString(),
          items: [
            { id: 'oats', name: 'Berry overnight oats', nutrition: { kcal: 350, proteinG: 15, carbsG: 52, fatG: 9 } },
            { id: 'yogurt', name: 'Greek yogurt', nutrition: { kcal: 120, proteinG: 16, carbsG: 8, fatG: 3 } },
          ],
        },
        {
          id: 'lunch', userId: 'fictional-user',
          consumedAt: new Date(start.getTime() + 12 * 3_600_000).toISOString(),
          items: [{
            id: 'bowl', name: 'Chicken and quinoa bowl',
            nutrition: options.mealFixture === 'over'
              ? { kcal: 2200, proteinG: 125, carbsG: 280, fatG: 68 }
              : { kcal: 540, proteinG: 39, carbsG: 61, fatG: 17 },
          }],
        },
      ]
      return meals.filter(meal => Date.parse(meal.consumedAt) < end.getTime())
    },
  }
}
