import assert from 'node:assert/strict'
import { test } from 'node:test'
import { estimateNutrition, validateManualGoals } from '../../frontend/src/utils/nutritionCalculator.ts'
import {
  aggregateMeals, formatNutrient, localDayBounds, mealsOnLocalDate, nutrientProgress,
} from '../../frontend/src/utils/nutritionAggregation.ts'

process.env.TZ = 'America/New_York'

const fictionalProfile = {
  ageYears: 30, heightCm: 175, weightKg: 75,
  activity: 'moderate', goal: 'lose', equationSex: 'male',
}

const item = {
  id: 'fictional-item', name: 'Example lunch',
  nutrition: { kcal: 400, proteinG: 25, carbsG: 48, fatG: 12 },
}

function fictionalMeal(id, consumedAt, totals) {
  return { id, userId: 'fictional-user', consumedAt, items: [item], totals }
}

test('resting energy, maintenance expenditure, and macro targets match the hand calculation', () => {
  const estimate = estimateNutrition(fictionalProfile)
  assert.equal(estimate.ok, true)
  assert.ok(Math.abs(estimate.restingEnergyKcal - 1700.40) < 1e-9)
  assert.ok(Math.abs(estimate.tdeeKcal - 3060.72) < 1e-9)
  assert.deepEqual(estimate.targets, { kcal: 2755, proteinG: 138, carbsG: 344, fatG: 92 })
  assert.equal(validateManualGoals(estimate.targets).hasMismatch, false)
})

test('the second coefficient and the other activity and goal choices work', () => {
  const maintain = estimateNutrition({ ...fictionalProfile, equationSex: 'female', activity: 'light', goal: 'maintain' })
  assert.equal(maintain.ok, true)
  assert.ok(Math.abs(maintain.restingEnergyKcal - 1534.4) < 1e-9)
  assert.ok(Math.abs(maintain.tdeeKcal - 2378.32) < 1e-9)
  assert.equal(maintain.targets.kcal, 2378)
  const gain = estimateNutrition({ ...fictionalProfile, activity: 'vigorous', goal: 'gain' })
  assert.equal(gain.ok, true)
  assert.equal(gain.targets.kcal, 4115)
})

test('incomplete or invalid profiles fail with a reason', () => {
  for (const overrides of [
    { ageYears: 18 }, { ageYears: 79 }, { ageYears: 25.5 }, { heightCm: Infinity },
    { weightKg: 0 }, { activity: 'unknown' }, { goal: null }, { equationSex: undefined },
    { weightKg: 1, heightCm: 1, equationSex: 'female' },
  ]) {
    const result = estimateNutrition({ ...fictionalProfile, ...overrides })
    assert.equal(result.ok, false)
    assert.ok(result.reason)
  }
  assert.equal(estimateNutrition({}).ok, false)
  for (const ageYears of [19, 78]) {
    assert.equal(estimateNutrition({ ...fictionalProfile, ageYears }).ok, true)
  }
})

test('manual adjustments report invalid fields and calorie mismatch separately', () => {
  const manual = { kcal: 2000, proteinG: 100, carbsG: 200, fatG: 80 }
  assert.deepEqual(validateManualGoals(manual), {
    ok: true, macroKcal: 1920, differenceKcal: -80, hasMismatch: true,
  })
  assert.equal(validateManualGoals({ ...manual, kcal: 1929 }).hasMismatch, false)
  assert.equal(validateManualGoals({ ...manual, kcal: 1930 }).hasMismatch, true)
  assert.deepEqual(validateManualGoals({ ...manual, kcal: 0, proteinG: NaN, fatG: -1 }), {
    ok: false, invalidFields: ['kcal', 'proteinG', 'fatG'],
  })
  assert.equal(validateManualGoals({ ...manual, fatG: 0 }).ok, true)
})

test('local dates include the first instant and exclude the next midnight on DST transitions', () => {
  const spring = new Date(2026, 2, 8, 12)
  const { start, end } = localDayBounds(spring)
  assert.equal(start.toISOString(), '2026-03-08T05:00:00.000Z')
  assert.equal(end.toISOString(), '2026-03-09T04:00:00.000Z')
  const meals = [
    fictionalMeal('before', '2026-03-08T04:59:59Z'),
    fictionalMeal('first', '2026-03-08T00:00:00-05:00'),
    fictionalMeal('last', '2026-03-09T03:59:59Z'),
    fictionalMeal('next', '2026-03-09T04:00:00Z'),
    fictionalMeal('invalid', 'invalid'),
  ]
  assert.deepEqual(mealsOnLocalDate(meals, spring).map(meal => meal.id), ['first', 'last'])
  const fall = localDayBounds(new Date(2026, 10, 1, 12))
  assert.equal((fall.end - fall.start) / 3_600_000, 25)
})

test('meal totals take precedence and missing totals fall back to items', () => {
  const base = fictionalMeal('fallback', '2026-03-08T16:00:00Z')
  const totals = { kcal: 450, proteinG: 28, carbsG: 50, fatG: 14 }
  assert.deepEqual(aggregateMeals([base, { ...base, id: 'with-totals', totals }]), {
    kcal: 850, proteinG: 53, carbsG: 98, fatG: 26,
  })
  const zero = { kcal: 0, proteinG: 0, carbsG: 0, fatG: 0 }
  assert.deepEqual(aggregateMeals([{ ...base, totals: zero }]), zero)
  assert.deepEqual(aggregateMeals([]), zero)
})

test('progress preserves the overage and formatting uses kcal and grams', () => {
  assert.deepEqual(nutrientProgress(125, 100), {
    remaining: 0, over: 25, percentage: 125, fillPercentage: 100,
  })
  assert.deepEqual(nutrientProgress(0, 100), {
    remaining: 100, over: 0, percentage: 0, fillPercentage: 0,
  })
  assert.deepEqual(nutrientProgress(5, 0), {
    remaining: 0, over: 5, percentage: null, fillPercentage: 0,
  })
  assert.equal(formatNutrient(1234.45, 'kcal', 'en-US'), '1,234 kcal')
  assert.equal(formatNutrient(12.54, 'proteinG', 'en-US'), '12.5 g')
})
