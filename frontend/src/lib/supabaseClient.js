import { createClient } from '@supabase/supabase-js'

let supabase

export function getSupabaseClient() {
  if (supabase) return supabase

  const url = import.meta.env.VITE_SUPABASE_URL
  const key = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY
  if (!url || url === 'https://your-project-ref.supabase.co' || !key?.startsWith('sb_publishable_') || key === 'sb_publishable_your_key') {
    throw new Error('Set the Supabase project URL and publishable key in frontend/.env.local.')
  }

  supabase = createClient(url, key)
  return supabase
}
