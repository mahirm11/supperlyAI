import assert from 'node:assert/strict'
import { test } from 'node:test'
import { createFictionalNutritionServices } from '../../frontend/src/services/nutrition.ts'
import { aggregateMeals, localDayBounds } from '../../frontend/src/utils/nutritionAggregation.ts'

function fixtureStorage() {
  const records = new Map()
  return {
    getItem: key => records.get(key) ?? null,
    setItem: (key, value) => records.set(key, value),
  }
}

test('fictional explicit saves survive recreating the service and keep their origin', async () => {
  const storage = fixtureStorage()
  const create = () => createFictionalNutritionServices({ storage })
  assert.equal(await create().readGoals(), null)
  assert.ok(await create().readProfile())
  assert.equal(await create().readGoals(), null)
  const targets = { kcal: 2000, proteinG: 100, carbsG: 250, fatG: 67 }
  await create().saveGoals({ targets, origin: 'manual' })
  assert.deepEqual(await create().readGoals(), { targets, origin: 'manual' })
  await create().saveGoals({ targets, origin: 'estimated' })
  assert.deepEqual(await create().readGoals(), { targets, origin: 'estimated' })
})

test('fictional services expose empty meals, overages and load failures', async () => {
  const storage = fixtureStorage()
  const { start, end } = localDayBounds(new Date(2026, 11, 2, 12))
  const create = mealFixture => createFictionalNutritionServices({ storage, mealFixture })
  assert.deepEqual(await create('empty').readMeals(start, end), [])
  assert.ok(aggregateMeals(await create('over').readMeals(start, end)).kcal > 2000)
  await assert.rejects(create('error').readMeals(start, end))
  const missing = createFictionalNutritionServices({ storage, missingProfile: true, goalError: true })
  assert.equal(await missing.readProfile(), null)
  await assert.rejects(missing.readGoals())
})
