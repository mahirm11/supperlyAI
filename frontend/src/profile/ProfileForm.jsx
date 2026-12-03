import { useEffect, useState } from 'react'
import { getSupabaseClient } from '../lib/supabaseClient.js'

const profileColumns = 'age_years,height_cm,weight_kg,activity,goal,equation_sex'
const kilogramsPerPound = 0.45359237

function toKilograms(value, unit) {
  return value === '' ? null : Number(value) * (unit === 'lb' ? kilogramsPerPound : 1)
}

export function ProfileForm({ userId }) {
  const [profile, setProfile] = useState(undefined)
  const [attempt, setAttempt] = useState(0)
  const [loadError, setLoadError] = useState(false)
  const [saveState, setSaveState] = useState('idle')
  const [heightUnit, setHeightUnit] = useState('cm')
  const [heightInput, setHeightInput] = useState(null)
  const [weightUnit, setWeightUnit] = useState('kg')
  const [weightInput, setWeightInput] = useState(null)
  const weightKg = weightInput === null
    ? profile?.weight_kg ?? null
    : toKilograms(weightInput.value, weightInput.unit)

  useEffect(() => {
    let active = true
    async function load() {
      try {
        const { data, error } = await getSupabaseClient().from('profiles')
          .select(profileColumns).eq('user_id', userId).maybeSingle()
        if (error) throw error
        if (active) setProfile(data)
      } catch {
        if (active) setLoadError(true)
      }
    }
    void load()
    return () => { active = false }
  }, [userId, attempt])

  async function save(event) {
    event.preventDefault()
    if (saveState === 'saving') return
    const fields = new FormData(event.currentTarget)
    const heightCm = heightUnit === 'cm'
      ? Number(fields.get('height_cm'))
      : Math.round((Number(fields.get('height_ft')) * 12 + Number(fields.get('height_in'))) * 254) / 100
    if (!Number.isFinite(heightCm) || heightCm < 1 || heightCm > 300) {
      setSaveState('invalid-height')
      return
    }
    if (weightKg === null || !Number.isFinite(weightKg) || weightKg < 1 || weightKg > 1000) {
      setSaveState('invalid-weight')
      return
    }
    const values = {
      age_years: Number(fields.get('age_years')),
      height_cm: heightCm,
      weight_kg: weightKg,
      activity: fields.get('activity'),
      goal: fields.get('goal'),
      equation_sex: fields.get('equation_sex') || null,
    }
    setSaveState('saving')
    try {
      const { error } = await getSupabaseClient().from('profiles')
        .upsert({ user_id: userId, ...values }, { onConflict: 'user_id' })

      if (error) throw error
      setProfile(values)
      setSaveState('saved')
    } catch {
      setSaveState('error')
    }
  }

  if (loadError) return (
    <>
      <p role="alert">CouldnÃ¢â‚¬â„¢t load your nutrition profile.</p>
      <button type="button" onClick={() => {
        setLoadError(false)
        setAttempt(value => value + 1)
      }}>Retry profile</button>
    </>
  )
  if (profile === undefined) return <p role="status">Loading nutrition profileÃ¢â‚¬Â¦</p>

  const heightCm = heightInput ?? profile?.height_cm ?? ''
  const totalInches = heightCm === '' ? null : Math.round(Number(heightCm) / 2.54 * 100) / 100
  const feet = totalInches === null ? '' : Math.floor(totalInches / 12)
  const inches = totalInches === null ? '' : Number((totalInches % 12).toFixed(2))
  const saving = saveState === 'saving'
  let displayedWeight = weightKg ?? ''
  if (weightInput?.unit === weightUnit) {
    displayedWeight = weightInput.value
  } else if (weightKg !== null && (weightUnit === 'lb' || weightInput !== null)) {
    const convertedWeight = weightUnit === 'lb' ? weightKg / kilogramsPerPound : weightKg
    displayedWeight = Number(convertedWeight.toFixed(2))
  }

  return (
    <form className="signup-form" onSubmit={save} onChange={() => setSaveState('idle')}>
      <h2>{profile ? 'Your nutrition profile' : 'Set up your nutrition profile'}</h2>
      <label htmlFor="profile-age">Age (years)</label>
      <input id="profile-age" name="age_years" type="number" min="13" max="130" step="1"
        defaultValue={profile?.age_years} disabled={saveState === 'saving'} required />
      <label htmlFor="profile-height-unit">Height unit</label>
      <select id="profile-height-unit" value={heightUnit} disabled={saving} onChange={event => setHeightUnit(event.target.value)}>
        <option value="cm">Centimeters (cm)</option>
        <option value="ft-in">Feet and inches (ft, in)</option>
      </select>
      {heightUnit === 'cm' ? (
        <>
          <label htmlFor="profile-height">Height (cm)</label>
          <input key="cm" id="profile-height" name="height_cm" type="number" min="1" max="300" step="any"
            defaultValue={heightCm} onChange={event => setHeightInput(event.target.value)} disabled={saving} required />
        </>
      ) : (
        <>
          <label htmlFor="profile-height-ft">Height (feet)</label>
          <input key="ft" id="profile-height-ft" name="height_ft" type="number" min="0" max="9" step="1"
            defaultValue={feet} disabled={saving} required
            onChange={event => {
              const enteredInches = event.currentTarget.form.elements.namedItem('height_in').value
              setHeightInput((Number(event.target.value) * 12 + Number(enteredInches)) * 2.54)
            }} />
          <label htmlFor="profile-height-in">Height (inches)</label>
          <input id="profile-height-in" name="height_in" type="number" min="0" max="11.99" step="0.01"
            defaultValue={inches} disabled={saving} required
            onChange={event => {
              const enteredFeet = event.currentTarget.form.elements.namedItem('height_ft').value
              setHeightInput((Number(enteredFeet) * 12 + Number(event.target.value)) * 2.54)
            }} />
        </>
      )}
      {saveState === 'invalid-height' && <p role="alert">Enter a height between 1 and 300 cm (maximum about 9 ft 10 in).</p>}
      <label htmlFor="profile-weight-unit">Weight unit</label>
      <select id="profile-weight-unit" value={weightUnit} disabled={saving}
        onChange={event => setWeightUnit(event.target.value)}>
        <option value="kg">Kilograms (kg)</option>
        <option value="lb">Pounds (lb)</option>
      </select>
      <label htmlFor="profile-weight">Weight ({weightUnit})</label>
      <input id="profile-weight" name="weight" type="number" step="any" value={displayedWeight}
        onChange={event => setWeightInput({ value: event.target.value, unit: weightUnit })}
        disabled={saving} required />
      {saveState === 'invalid-weight' && (
        <p role="alert">Enter a weight between 1 and 1,000 kg (about 2.2 to 2,204.6 lb).</p>
      )}
      <label htmlFor="profile-activity">Activity level</label>
      <select id="profile-activity" name="activity" defaultValue={profile?.activity ?? ''}
        disabled={saveState === 'saving'} required>
        <option value="" disabled>Select activity level</option>
        <option value="light">Sedentary or lightly active</option>
        <option value="moderate">Moderately active</option>
        <option value="vigorous">Vigorously active</option>
      </select>
      <label htmlFor="profile-goal">Fitness goal</label>
      <select id="profile-goal" name="goal" defaultValue={profile?.goal ?? ''}
        disabled={saveState === 'saving'} required>
        <option value="" disabled>Select your goal</option>
        <option value="lose">Lose weight</option>
        <option value="maintain">Maintain weight</option>
        <option value="gain">Gain weight</option>
      </select>
      <label htmlFor="profile-sex">Sex used for calorie estimation (optional)</label>
      <select id="profile-sex" name="equation_sex" defaultValue={profile?.equation_sex ?? ''}
        disabled={saveState === 'saving'} aria-describedby="profile-sex-help">
        <option value="">Skip and set goals manually</option>
        <option value="female">Female</option>
        <option value="male">Male</option>
      </select>
      <p id="profile-sex-help">The calorie equation also requires an age from 19 to 78.</p>
      <button type="submit" disabled={saveState === 'saving'}>
        {saveState === 'saving' ? 'SavingÃ¢â‚¬Â¦' : 'Save profile'}
      </button>
      {saveState === 'saved' && <p role="status">Profile saved.</p>}
      {saveState === 'error' && <p role="alert">CouldnÃ¢â‚¬â„¢t save your profile. Try again.</p>}
    </form>
  )
}
