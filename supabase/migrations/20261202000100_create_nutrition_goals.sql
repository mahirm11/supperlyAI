create table public.nutrition_goals (
  user_id uuid primary key references auth.users (id) on delete cascade,
  kcal numeric not null check (kcal > 0 and kcal < 'Infinity'::numeric),
  protein_g numeric not null check (protein_g >= 0 and protein_g < 'Infinity'::numeric),
  carbs_g numeric not null check (carbs_g >= 0 and carbs_g < 'Infinity'::numeric),
  fat_g numeric not null check (fat_g >= 0 and fat_g < 'Infinity'::numeric),
  origin text not null check (origin in ('manual', 'estimated')),
  updated_at timestamptz not null default now()
);

alter table public.nutrition_goals enable row level security;

revoke all on table public.nutrition_goals from public, anon, authenticated;
grant select, insert, update on table public.nutrition_goals to authenticated;

create policy "Users can read their nutrition goals"
  on public.nutrition_goals for select to authenticated
  using ((select auth.uid()) = user_id);

create policy "Users can create their nutrition goals"
  on public.nutrition_goals for insert to authenticated
  with check ((select auth.uid()) = user_id);

create policy "Users can update their nutrition goals"
  on public.nutrition_goals for update to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);
