import { useState } from 'react'
import type { FormEvent } from 'react'
import { nutrientKeys } from '../nutrition/types.ts'
import type { Nutrient, Nutrition } from '../nutrition/types.ts'
import { nutrientLabels } from '../nutrition/labels.ts'
import { formatNutrient } from '../utils/nutritionAggregation.ts'
import { validateManualGoals } from '../utils/nutritionCalculator.ts'
import { useNutritionGoals } from '../services/useNutritionGoals.ts'
import type { NutritionServices, SavedGoals } from '../services/nutrition.ts'
import '../styles/dashboard.css'

function fieldsFrom(targets: Nutrition | null): Record<Nutrient, string> {
  return {
    kcal: targets ? String(targets.kcal) : '',
    proteinG: targets ? String(targets.proteinG) : '',
    carbsG: targets ? String(targets.carbsG) : '',
    fatG: targets ? String(targets.fatG) : '',
  }
}

function GoalForm({ services, saved, estimate }: {
  services: NutritionServices
  saved: SavedGoals | null
  estimate: Nutrition | null
}) {
  const [fields, setFields] = useState(() => fieldsFrom(saved?.targets ?? estimate))
  const [origin, setOrigin] = useState(saved?.origin ?? (estimate ? 'estimated' : 'manual'))
  const [status, setStatus] = useState<'idle' | 'saving' | 'saved' | 'error'>('idle')
  const [submitted, setSubmitted] = useState(false)
  const numeric = (key: Nutrient) => fields[key].trim() ? Number(fields[key]) : NaN
  const targets = { kcal: numeric('kcal'), proteinG: numeric('proteinG'), carbsG: numeric('carbsG'), fatG: numeric('fatG') }
  const validation = validateManualGoals(targets)

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSubmitted(true)
    if (!validation.ok || status === 'saving') return
    setStatus('saving')
    try {
      await services.saveGoals({ targets, origin })
      setStatus('saved')
      setSubmitted(false)
    } catch {
      setStatus('error')
    }
  }

  function restore() {
    setFields(fieldsFrom(estimate))
    setOrigin('estimated')
    setStatus('idle')
    setSubmitted(false)
  }

  return (
    <div className="nutrition-grid">
      <section className="nutrition-panel" aria-labelledby="estimates-title">
        <h2 id="estimates-title">Daily estimate</h2>
        {estimate ? (
          <>
            <dl className="nutrition-details">
              {nutrientKeys.map(key => (
                <div key={key}><dt>{nutrientLabels[key]}</dt><dd>{formatNutrient(estimate[key], key)}</dd></div>
              ))}
            </dl>
            <button type="button" onClick={restore} disabled={status === 'saving'} form="nutrition-goals-form">Restore estimate</button>
            <p className="nutrition-muted">Save your goals to apply the estimate.</p>
          </>
        ) : <p>An estimate is unavailable. You can enter your own targets.</p>}
      </section>
      <section className="nutrition-panel" aria-labelledby="targets-title">
        <h2 id="targets-title">Your daily targets</h2>
        <form id="nutrition-goals-form" onSubmit={save} noValidate>
          <fieldset className="nutrition-fields" disabled={status === 'saving'} aria-label="Daily targets">
            {nutrientKeys.map(key => {
              const invalid = submitted && !validation.ok && validation.invalidFields.some(field => field === key)
              return (
                <div key={key}>
                  <label htmlFor={key}>{nutrientLabels[key]} ({key === 'kcal' ? 'kcal' : 'g'})</label>
                  <input id={key} name={key} type="number" min={0} step="any" required value={fields[key]}
                    aria-invalid={invalid} aria-describedby={invalid ? `${key}-error` : undefined}
                    onChange={event => {
                      setFields({ ...fields, [key]: event.target.value })
                      setOrigin('manual')
                      setStatus('idle')
                    }} />
                  {invalid && <p id={`${key}-error`} className="nutrition-over">
                    {key === 'kcal' ? 'Enter a number greater than zero.' : 'Enter zero or a positive number.'}
                  </p>}
                </div>
              )
            })}
          </fieldset>
          {submitted && !validation.ok && <p role="alert">Check the highlighted targets.</p>}
          {validation.ok && validation.hasMismatch && (
            <p className="nutrition-over" role="status">
              Your macros imply {formatNutrient(validation.macroKcal, 'kcal')}, {formatNutrient(Math.abs(validation.differenceKcal), 'kcal')}{' '}
              {validation.differenceKcal > 0 ? 'above' : 'below'} your calorie target. You can still save.
            </p>
          )}
          <button className="nutrition-primary" disabled={status === 'saving'}>{status === 'saving' ? 'Saving…' : 'Save goals'}</button>
          {status === 'saved' && <p role="status">Goals saved.</p>}
          {status === 'error' && <p role="alert">Couldn’t save your goals. Try again.</p>}
        </form>
      </section>
    </div>
  )
}

export function Goals({ services, dashboardHref, fictional = false }: {
  services: NutritionServices
  dashboardHref: string
  fictional?: boolean
}) {
  const { state, retry } = useNutritionGoals(services)
  return (
    <main className="nutrition-shell">
      <header className="nutrition-header">
        {fictional && <p className="nutrition-fixture">Fictional data preview</p>}
        <h1>Nutrition goals</h1>
        <nav aria-label="Nutrition navigation"><a href={dashboardHref}>Back to dashboard</a></nav>
      </header>
      {state.status === 'loading' && <p role="status">Loading nutrition goals…</p>}
      {state.status === 'error' && <div role="alert">Couldn’t load nutrition goals. <button onClick={retry}>Retry goals</button></div>}
      {state.status === 'ready' && <GoalForm services={services} saved={state.saved} estimate={state.estimate} />}
    </main>
  )
}
