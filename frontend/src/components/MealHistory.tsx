import type { Meal, Nutrition } from '../nutrition/types.ts'
import { nutrientKeys } from '../nutrition/types.ts'
import { nutrientLabels } from '../nutrition/labels.ts'
import { formatNutrient, mealNutrition } from '../utils/nutritionAggregation.ts'

function NutritionDetails({ nutrition }: { nutrition: Nutrition }) {
  return (
    <dl className="nutrition-details">
      {nutrientKeys.map(key => (
        <div key={key}><dt>{nutrientLabels[key]}</dt><dd>{formatNutrient(nutrition[key], key)}</dd></div>
      ))}
    </dl>
  )
}

export function MealHistory({ meals, total }: { meals: readonly Meal[]; total: Nutrition }) {
  return (
    <section className="nutrition-panel" aria-label="Meal history">
      <h2>Meal history</h2>
      {meals.length === 0 && <p>No meals logged today.</p>}
      <ul className="nutrition-meals">
        {meals.map(meal => (
          <li key={meal.id}>
            <h3>Meal · <time dateTime={meal.consumedAt}>
              {new Date(meal.consumedAt).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}
            </time></h3>
            {meal.items.length > 0 && <ul>{meal.items.map(item => <li key={item.id}>{item.name}</li>)}</ul>}
            <NutritionDetails nutrition={mealNutrition(meal)} />
          </li>
        ))}
      </ul>
      <h3>Daily total</h3>
      <NutritionDetails nutrition={total} />
    </section>
  )
}
