import type { SupabaseClient } from '@supabase/supabase-js'
import type { NutritionServices } from './nutrition.ts'

export function createSupabaseNutritionServices(client: SupabaseClient, userId: string): NutritionServices {
  return {
    async readProfile() {
      const { data, error } = await client.from('profiles')
        .select('age_years,height_cm,weight_kg,activity,goal,equation_sex')
        .eq('user_id', userId)
        .maybeSingle()
      if (error) throw error
      if (!data) return null

      return {
        ageYears: data.age_years,
        heightCm: data.height_cm,
        weightKg: data.weight_kg,
        activity: data.activity,
        goal: data.goal,
        equationSex: data.equation_sex,
      }
    },

    async readGoals() {
      const { data, error } = await client.from('nutrition_goals')
        .select('kcal,protein_g,carbs_g,fat_g,origin')
        .eq('user_id', userId)
        .maybeSingle()
      if (error) throw error
      if (!data) return null

      return {
        origin: data.origin,
        targets: {
          kcal: data.kcal,
          proteinG: data.protein_g,
          carbsG: data.carbs_g,
          fatG: data.fat_g,
        },
      }
    },

    async saveGoals({ targets, origin }) {
      const { error } = await client.from('nutrition_goals').upsert({
        user_id: userId,
        kcal: targets.kcal,
        protein_g: targets.proteinG,
        carbs_g: targets.carbsG,
        fat_g: targets.fatG,
        origin,
        updated_at: new Date().toISOString(),
      }, { onConflict: 'user_id' })
      if (error) throw error
    },

    async readMeals() {
      return []
    },
  }
}
