import { useEffect, useState } from 'react'
import { getSupabaseClient } from './lib/supabaseClient.js'
import { ProfileForm } from './profile/ProfileForm.jsx'
import { SignedInNutrition } from './pages/SignedInNutrition.tsx'
import './App.css'

function App() {
  const [session, setSession] = useState(undefined)
  const [mode, setMode] = useState('signup')
  const [pending, setPending] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [{ auth, setupError }] = useState(() => {
    try {
      return { auth: getSupabaseClient().auth }
    } catch (cause) {
      return { setupError: cause.message }
    }
  })
  const signingUp = mode === 'signup'

  useEffect(() => {
    if (!auth) return
    const { data: { subscription } } = auth.onAuthStateChange(
      (_event, nextSession) => setSession(nextSession),
    )
    return () => subscription.unsubscribe()
  }, [auth])

  async function submit(event) {
    event.preventDefault()
    if (pending) return

    const fields = new FormData(event.currentTarget)
    const email = fields.get('email').trim()
    const password = fields.get('password')
    const fullName = signingUp ? fields.get('fullName').trim() : ''
    setError('')
    setNotice('')

    if (signingUp && !fullName) {
      setError('Enter your full name.')
      return
    }
    if (signingUp && password !== fields.get('confirmPassword')) {
      setError('Passwords must match.')
      return
    }

    const form = event.currentTarget
    setPending(true)
    try {
      const result = signingUp
        ? await auth.signUp({ email, password, options: { data: { full_name: fullName } } })
        : await auth.signInWithPassword({ email, password })

      if (result.error) throw result.error
      form.reset()
      if (signingUp && !result.data.session) {
        setMode('login')
        setNotice('Check your email for a confirmation link, then sign in.')
      }
    } catch (cause) {
      setError(cause.message || 'Authentication failed. Try again.')
    } finally {
      setPending(false)
    }
  }

  async function signOut() {
    if (pending) return
    setError('')
    setNotice('')
    setPending(true)
    try {
      const { error: signOutError } = await auth.signOut({ scope: 'local' })
      if (signOutError) throw signOutError
      setMode('login')
    } catch (cause) {
      setError(cause.message || 'Sign-out failed. Try again.')
    } finally {
      setPending(false)
    }
  }

  function changeMode() {
    setMode(signingUp ? 'login' : 'signup')
    setError('')
    setNotice('')
  }

  const view = new URLSearchParams(window.location.search).get('view')
  if (session && (view === 'dashboard' || view === 'goals')) {
    return <SignedInNutrition key={session.user.id} userId={session.user.id} view={view} />
  }

  return (
    <main className="page">
      <div className="signup-container">
        <h1>Welcome to Supperly AI!</h1>
        {setupError ? <p role="alert">{setupError}</p> : session === undefined ? (
          <p role="status">Checking your session…</p>
        ) : session ? (
          <>
            <h2>Account</h2>
            <p>Signed in as {session.user.email}.</p>
            <p><a href="?view=dashboard">Nutrition dashboard</a> · <a href="?view=goals">Edit nutrition goals</a></p>
            <ProfileForm key={session.user.id} userId={session.user.id} />
            <button type="button" onClick={signOut} disabled={pending}>
              {pending ? 'Signing out…' : 'Sign out'}
            </button>
          </>
        ) : (
          <>
            <p className="subtitle">
              {signingUp ? 'Create your account and personalize your nutrition journey.' : 'Sign in to your account.'}
            </p>
            {notice && <p role="status">{notice}</p>}
            <form className="signup-form" key={mode} onSubmit={submit}>
              <h2>{signingUp ? 'Account Information' : 'Sign in'}</h2>
              {signingUp && (
                <>
                  <label htmlFor="full-name">Full Name</label>
                  <input id="full-name" name="fullName" type="text" autoComplete="name" required />
                </>
              )}
              <label htmlFor="email">Email Address</label>
              <input id="email" name="email" type="email" autoComplete="email" required />
              <label htmlFor="password">Password</label>
              <input id="password" name="password" type="password"
                autoComplete={signingUp ? 'new-password' : 'current-password'} required />
              {signingUp && (
                <>
                  <label htmlFor="confirm-password">Confirm Password</label>
                  <input id="confirm-password" name="confirmPassword" type="password"
                    autoComplete="new-password" required />
                </>
              )}
              <button type="submit" disabled={pending}>
                {pending ? 'Please wait…' : signingUp ? 'Create Account' : 'Sign in'}
              </button>
            </form>
            <div className="login-link">
              <button type="button" onClick={changeMode} disabled={pending}>
                {signingUp ? 'Already have an account? Sign in' : 'Need an account? Sign up'}
              </button>
            </div>
          </>
        )}
        {error && <p role="alert">{error}</p>}
      </div>
    </main>
  )
}

export default App
