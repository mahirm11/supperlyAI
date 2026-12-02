create table public.profiles (
  user_id uuid primary key references auth.users (id) on delete cascade,
  age_years smallint not null check (age_years between 13 and 130),
  height_cm numeric not null check (height_cm between 1 and 300),
  weight_kg numeric not null check (weight_kg between 1 and 1000),
  activity text not null check (activity in ('light', 'moderate', 'vigorous')),
  goal text not null check (goal in ('lose', 'maintain', 'gain')),
  equation_sex text check (equation_sex in ('male', 'female'))
);

alter table public.profiles enable row level security;

revoke all on table public.profiles from public, anon, authenticated;
grant select, insert on table public.profiles to authenticated;
grant update (user_id, age_years, height_cm, weight_kg, activity, goal, equation_sex)
  on table public.profiles to authenticated;

create policy "Users can read their profile"
  on public.profiles for select to authenticated
  using ((select auth.uid()) = user_id);

create policy "Users can create their profile"
  on public.profiles for insert to authenticated
  with check ((select auth.uid()) = user_id);

create policy "Users can update their profile"
  on public.profiles for update to authenticated
  using ((select auth.uid()) = user_id)
  with check ((select auth.uid()) = user_id);
