import { nutrientKeys } from '../nutrition/types.ts'
import type { Nutrition, NutritionProfile } from '../nutrition/types.ts'

const activityFactors = { light: 1.55, moderate: 1.8, vigorous: 2.2 }
const goalFactors = { lose: 0.9, maintain: 1, gain: 1.1 }
const sexCoefficients = { male: 5, female: -161 }

type Estimate =
  | { ok: true; restingEnergyKcal: number; tdeeKcal: number; targets: Nutrition }
  | { ok: false; reason: string }

function isPositive(value: number | null | undefined): value is number {
  return typeof value === 'number' && Number.isFinite(value) && value > 0
}

export function estimateNutrition(profile: NutritionProfile): Estimate {
  const { ageYears, heightCm, weightKg, activity, goal, equationSex } = profile
  if (!isPositive(ageYears) || !Number.isInteger(ageYears) || ageYears < 19 || ageYears > 78) {
    return { ok: false, reason: 'Estimation requires an age from 19 to 78.' }
  }
  if (!isPositive(heightCm) || !isPositive(weightKg)) {
    return { ok: false, reason: 'Enter a positive height in cm and weight in kg.' }
  }
  if (!activity || !Object.hasOwn(activityFactors, activity)) {
    return { ok: false, reason: 'Select an activity level.' }
  }
  if (!goal || !Object.hasOwn(goalFactors, goal)) {
    return { ok: false, reason: 'Select a fitness goal.' }
  }
  if (!equationSex || !Object.hasOwn(sexCoefficients, equationSex)) {
    return { ok: false, reason: 'Choose an input for the equation or set goals manually.' }
  }

  const restingEnergyKcal = 9.99 * weightKg + 6.25 * heightCm - 4.92 * ageYears
    + sexCoefficients[equationSex]
  const tdeeKcal = restingEnergyKcal * activityFactors[activity]
  const kcal = tdeeKcal * goalFactors[goal]
  if (!isPositive(kcal) || Math.round(kcal) === 0) {
    return { ok: false, reason: 'These profile values do not produce a usable estimate.' }
  }
  return {
    ok: true,
    restingEnergyKcal,
    tdeeKcal,
    targets: {
      kcal: Math.round(kcal),
      proteinG: Math.round(kcal * 0.20 / 4),
      carbsG: Math.round(kcal * 0.50 / 4),
      fatG: Math.round(kcal * 0.30 / 9),
    },
  }
}

export function validateManualGoals(targets: Nutrition) {
  const invalidFields = nutrientKeys.filter(key =>
    !Number.isFinite(targets[key]) || targets[key] < 0 || (key === 'kcal' && targets[key] === 0),
  )
  if (invalidFields.length > 0) return { ok: false as const, invalidFields }

  const macroKcal = 4 * targets.proteinG + 4 * targets.carbsG + 9 * targets.fatG
  if (!Number.isFinite(macroKcal)) {
    return { ok: false as const, invalidFields: ['proteinG', 'carbsG', 'fatG'] as const }
  }
  const differenceKcal = macroKcal - targets.kcal
  return { ok: true as const, macroKcal, differenceKcal, hasMismatch: Math.abs(differenceKcal) > 9 }
}
