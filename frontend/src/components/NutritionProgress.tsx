import { formatNutrient, nutrientProgress } from '../utils/nutritionAggregation.ts'
import type { Nutrient } from '../nutrition/types.ts'
import { nutrientLabels } from '../nutrition/labels.ts'

export function NutritionProgress({ nutrient, consumed, target }: {
  nutrient: Nutrient
  consumed: number
  target?: number
}) {
  const format = (value: number) => formatNutrient(value, nutrient)
  const progress = target === undefined ? null : nutrientProgress(consumed, target)
  const label = nutrientLabels[nutrient]
  return (
    <div className={nutrient === 'kcal' ? 'nutrition-calories' : 'nutrition-macro'}>
      <h3>{label}</h3>
      <p className="nutrition-values">
        <strong>{format(consumed)}</strong>
        {target === undefined ? ' consumed' : <> / {format(target)} target</>}
      </p>
      {progress && (
        <>
          {progress.percentage !== null && (
            <progress aria-label={label} value={progress.fillPercentage} max={100} />
          )}
          <p className={progress.over > 0 ? 'nutrition-over' : 'nutrition-muted'}>
            {progress.over > 0 ? `${format(progress.over)} over target` : `${format(progress.remaining)} remaining`}
            {progress.percentage !== null && ` · ${Math.round(progress.percentage)}%`}
          </p>
        </>
      )}
    </div>
  )
}
