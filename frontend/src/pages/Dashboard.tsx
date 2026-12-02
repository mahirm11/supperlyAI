import { useEffect, useState } from 'react'
import type { Meal } from '../nutrition/types.ts'
import { aggregateMeals, localDayBounds, mealsOnLocalDate } from '../utils/nutritionAggregation.ts'
import type { NutritionServices } from '../services/nutrition.ts'
import { useNutritionGoals } from '../services/useNutritionGoals.ts'
import { MealHistory } from '../components/MealHistory.tsx'
import { NutritionProgress } from '../components/NutritionProgress.tsx'
import '../styles/dashboard.css'

type MealState =
  | { status: 'loading' | 'error' }
  | { status: 'ready'; meals: readonly Meal[] }

export function Dashboard({ services, goalsHref, logHref, profileHref, fictional = false }: {
  services: NutritionServices
  goalsHref: string
  logHref?: string
  profileHref?: string
  fictional?: boolean
}) {
  const [date, setDate] = useState(() => new Date())
  const [mealState, setMealState] = useState<MealState>({ status: 'loading' })
  const day = localDayBounds(date).start.getTime()
  const [request, setRequest] = useState(0)
  const { state: goals, retry: retryGoals } = useNutritionGoals(services)

  useEffect(() => {
    let active = true
    const reference = new Date(day)
    const { start, end } = localDayBounds(reference)
    setMealState({ status: 'loading' })
    services.readMeals(start, end).then(
      meals => { if (active) setMealState({ status: 'ready', meals: mealsOnLocalDate(meals, reference) }) },
      () => { if (active) setMealState({ status: 'error' }) },
    )
    return () => { active = false }
  }, [services, day, request])

  useEffect(() => {
    const updateDay = () => setDate(new Date())
    const refresh = () => {
      updateDay()
      setRequest(value => value + 1)
    }
    const unsubscribe = services.subscribeToMeals?.(refresh)
    const midnight = localDayBounds(new Date(day)).end
    const timer = window.setTimeout(updateDay, Math.max(0, midnight.getTime() - Date.now()) + 10)
    window.addEventListener('focus', refresh)
    return () => {
      unsubscribe?.()
      window.clearTimeout(timer)
      window.removeEventListener('focus', refresh)
    }
  }, [services, day])

  const targets = goals.status === 'ready' ? goals.saved?.targets ?? goals.estimate : null
  const total = mealState.status === 'ready' ? aggregateMeals(mealState.meals) : null
  return (
    <main className="nutrition-shell">
      <header className="nutrition-header">
        {fictional && <p className="nutrition-fixture">Fictional data preview</p>}
        <h1>Today’s nutrition</h1>
        <p>{date.toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric' })}</p>
        <nav aria-label="Nutrition navigation">
          {logHref ? <a className="nutrition-primary" href={logHref}>Log a meal</a> : <span>Meal logging unavailable</span>}
          <a href={goalsHref}>Edit nutrition goals</a>
          {profileHref ? <a href={profileHref}>Profile</a> : <span>Profile unavailable</span>}
        </nav>
      </header>
      {goals.status === 'loading' && <p role="status">Loading nutrition goals…</p>}
      {goals.status === 'error' && <div role="alert">Couldn’t load nutrition goals. <button onClick={retryGoals}>Retry goals</button></div>}
      {goals.status === 'ready' && (
        <p className="nutrition-muted">
          {goals.saved ? 'Using saved goals.' : targets ? 'Using estimated goals.' : 'Set your goals to see daily progress.'}
        </p>
      )}
      {mealState.status === 'loading' && <p role="status">Loading today’s meals…</p>}
      {mealState.status === 'error' && (
        <div role="alert">Couldn’t load meals. <button onClick={() => setRequest(value => value + 1)}>Retry meals</button></div>
      )}
      {mealState.status === 'ready' && total && (
        <div className="nutrition-grid">
          <section className="nutrition-panel" aria-labelledby="intake-title">
            <h2 id="intake-title">Daily intake</h2>
            <NutritionProgress nutrient="kcal" consumed={total.kcal} target={targets?.kcal} />
            <div className="nutrition-macros">
              {(['proteinG', 'carbsG', 'fatG'] as const).map(nutrient => (
                <NutritionProgress key={nutrient} nutrient={nutrient} consumed={total[nutrient]} target={targets?.[nutrient]} />
              ))}
            </div>
          </section>
          <MealHistory meals={mealState.meals} total={total} />
        </div>
      )}
    </main>
  )
}
