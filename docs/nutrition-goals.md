# Nutrition goals and daily totals

## Estimation

Basal metabolic rate is energy used under standardized resting conditions. The
Mifflin–St Jeor study estimated resting energy expenditure (REE). SupperlyAI uses
that estimate as the resting component of total daily energy expenditure (TDEE),
which also includes activity and digestion.

1. Calculate REE in kcal/day as
   `9.99 × weightKg + 6.25 × heightCm − 4.92 × ageYears + coefficient`.
   The study's male and female coefficients are +5 and −161.
2. Multiply REE by 1.55 (sedentary/light), 1.80 (active/moderate), or 2.20
   (vigorous) for estimated TDEE. The app uses representative values from the
   FAO activity ranges as a rough approximation. Confirm the mapping when the
   onboarding activity categories are available.
3. Multiply estimated TDEE by 0.90 for lose, 1.00 for maintain, or 1.10 for gain.
   These are product defaults and have no associated prediction of weight change.
4. Allocate 20% of target energy to protein, 50% to carbohydrates, and 30% to
   fat. Convert the shares to grams at 4, 4, and 9 kcal/g, respectively.
   Round each output independently after calculating it at full precision.

For a fictional 30-year-old at 175 cm and 75 kg using the male coefficient,
REE is 749.25 + 1093.75 − 147.60 + 5 = 1700.40 kcal/day. At moderate
activity, TDEE is 1700.40 × 1.80 = 3060.72 kcal/day. The lose target is
3060.72 × 0.90 = 2754.648 kcal/day. Rounded outputs are 2755 kcal, 138 g
protein, 344 g carbohydrates, and 92 g fat.

This is a deterministic calculation using a published regression equation.
It gives general estimates for adults and does not provide medical guidance.
The estimator accepts whole ages 19–78, the range of the original sample.
Missing or invalid inputs return a reason for the interface to show alongside
a manual option. The estimate can also be unsuitable for needs outside the
model, such as pregnancy or lactation. Use the equation input explicitly
provided by the user. Height and weight must be finite and positive.

Manual targets require positive calories and finite, nonnegative macro grams.
The validator reports the signed difference between energy implied by macros
and the entered calorie target. A difference greater than 9 kcal in either
direction triggers a warning. Independent rounding of all four estimates
can account for up to 9 kcal. A mismatch still permits saving.

## Daily totals

The meal adapter supplies authorized meals and consumption timestamps with
a UTC or explicit offset. The utilities use browser-local midnight through
the following local midnight, with an exclusive end. Use the same bounds
when querying the data source. A supplied meal total takes precedence.
When a total is missing, sum the logged item quantities' nutrient values.
Keep the meal reads and refresh logic in the service layer when connecting
the dashboard. A zero target has no percentage. Show the amount over target
while capping the progress bar at 100%.

## Running the tests

Run `node --test tests/frontend/nutrition.test.mjs` from the repository root
with Node 24. The tests use Node's TypeScript stripping and fictional data.
Shared TypeScript and Vite configuration will be handled during integration.

## Sources

- [Mifflin et al., resting energy expenditure equation](https://pubmed.ncbi.nlm.nih.gov/2305711/)
- [FAO/WHO/UNU, adult physical activity levels](https://www.fao.org/4/Y5686e/y5686e07.htm)
- [Hall et al., weight change and energy imbalance](https://www.sciencedirect.com/science/article/pii/S014067361160812X)
- [Health Canada, adult macronutrient reference ranges](https://www.canada.ca/en/health-canada/services/food-nutrition/healthy-eating/dietary-reference-intakes/tables/reference-values-macronutrients.html)
- [FDA, general energy conversion factors](https://www.govinfo.gov/content/pkg/CFR-2025-title21-vol2/xhtml/CFR-2025-title21-vol2-sec101-9.html)

## Stage 2 preview

Mount the named `NutritionPreview` export from
`frontend/src/pages/NutritionPreview.tsx` in an isolated React/Vite entry
with automatic JSX enabled. The preview uses a fictional profile and
meals, and stores explicit goal saves in the current browser's local
storage. Dashboard and Goals accept a `NutritionServices` adapter and
navigation destinations as props. The preview supplies only the routes
it implements.

Use the following query parameters to exercise the preview states.

| Query parameter | State |
| --- | --- |
| `view=goals` | Goal editor |
| `meals=empty` | Empty history |
| `meals=over` | Intake over the estimate |
| `meals=error` | Meal load failure |
| `profile=missing` | Unavailable estimate and manual entry |
| `goals=error` | Goal load failure |

Run the domain and fixture suites with
`node --test tests/frontend/nutrition.test.mjs tests/frontend/nutrition-preview.test.mjs`.
