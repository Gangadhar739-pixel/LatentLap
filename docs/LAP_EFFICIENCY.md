# ML-based lap energy-efficiency estimation from Formula 1 telemetry

The 2026 power-unit regulations motivate a historical experiment. Can two nearly equal lap times require different amounts of positive mechanical work? The estimates cannot validate fuel use, battery discharge, electrical recovery or 2026 car performance. No independent power measurements are available.

## Reproduce the analysis

From the repository root with Python 3.12 and the requirements installed, run

```bash
python -m energy.lap_work
python -m energy.work_models
python -m streamlit run Home.py
```

The included tables support offline viewing. The first command retrieves [OpenF1](https://openf1.org/docs/) laps, car_data, stints and race_control into cache/monza on first use. FastF1 integrates distance. A failed download stops the build. Reuse complete cached files or retry the request. Both commands replace generated results in data/lap_work. Run them together after editing config.yaml. Match session IDs, circuit length, braking window and grid-aligned sections. The first section supplies the minimum-speed feature. The optional full distance trace uses locally built telemetry_clean.parquet. Trained validation winners stay local as joblib files. The dashboard reads saved predictions without loading models.

## Data quality and physics

Exclude the race start, pit transitions, neutralised laps identified from race control, missing lap times, inconsistent complete sector sums, missing telemetry, gaps above 1.5 s and invalid distance traces. A missing sector alone is allowed when lap timing and telemetry are complete, as on car 16 lap 52 in 2024. This OpenF1 workflow uses timing consistency checks instead of FastF1's IsAccurate flag. See excluded.csv for rejected laps.

Interpolate speed and throttle at lap boundaries only when readings bracket the boundary within the gap limit. Integrate speed over time, require reconstructed length within 5%, then scale to 5,793 m. Interpolate on a 10 m grid with a final 3 m interval. Hold gear and brake until the next reading. The first positive brake position uses the original trace. Distance normalization cannot remove local position errors.

For entry and exit speed u and v in m/s, sum max(0, ½m(v² − u²) + ½ρ CdA u² Δs + Crr m g Δs) and divide by one million for MJ. Negative totals contribute zero. The level-road assumptions in config.yaml come from the supplied pilot. Constant mass, wind-free conditions and fixed drag simplify the calculations. At 200 km/h, a constant-speed 5,793 m lap would require about 11.41 MJ against resistance alone under these assumptions. Acceleration adds work during a real lap.

The optional score is work × (time / best clean time)^weight. The default weight of one penalizes a 1% slower time by 1% at the same work. Plot work and time separately before drawing conclusions. Descriptive scores use the driver's race best. Model folds freeze the reference to the training best. Matched-pace search restricts results to the same stint and a user-selected time tolerance. Traffic and fuel load remain potential confounders.

## Monza validation

| Session | Car | Laps | Mean time (s) | Mean work (MJ) |
|---|---:|---:|---:|---:|
| 2024 · 9590 | 16 | 50 | 83.949 | 31.042 |
| 2024 · 9590 | 4 | 48 | 83.608 | 30.297 |
| 2025 · 9912 | 16 | 50 | 83.034 | 31.066 |
| 2025 · 9912 | 4 | 50 | 82.877 | 29.913 |

Against the 2025 baseline, 2024 mean work was about 0.024 MJ lower for car 16 and 0.384 MJ higher for car 4. This comparison describes different races under common assumptions. It cannot rank drivers or power units.

The pilot retained 15,748 samples across laps 2–14 and 17–53. Lap 50 versus 49 took 0.006 s less and required 0.111 MJ more. Over the first chicane window (200–1,200 m), it took 0.061 s less and required 0.030 MJ less. Changing drag area by ±10% moved the mean from 31.042 MJ to 29.196–32.890 MJ. The absolute estimate is sensitive to vehicle assumptions.

## Predicting later laps

Use car 16 in 2024 only. Four inputs describe first braking position between 200 and 900 m, minimum chicane speed, mean absolute throttle change in percentage points and distance fraction at ≥98% throttle. Lap identifiers, timing and energy terms stay outside the inputs. The same four features predict work, lap time and the experimental score in separate fits. These are retrospective estimates from completed laps.

For the first 40 laps, train on 16, 22, 28 and 34 observations and validate on the next six. Hold out laps 44–53. This chronological split shares a stint across the boundary. A separate development check trains on the first 13 laps and evaluates 27 from the second stint. The training mean won that check with 0.421 MJ MAE. See stint_check.csv.

| Work model | CV MAE (MJ) | Test MAE (MJ) | RMSE (MJ) | R² |
|---|---:|---:|---:|---:|
| Training mean | 0.279 | 0.350 | 0.453 | −0.312 |
| Ridge | 0.326 | 0.335 | 0.429 | −0.175 |
| Random Forest | 0.296 | 0.425 | 0.496 | −0.573 |
| Gradient Boosting | 0.272 | 0.432 | 0.495 | −0.563 |

Gradient Boosting won validation among regressors. Ridge had the lowest final MAE. Every work model had negative test R². Prefer the direct calculation when the trace is available. Exact SHAP explains the validation winner against the development data and verifies the sum against each prediction. For lap 50 it estimates 30.971 MJ against 31.194 MJ calculated, an error of −0.223 MJ. Feature contributions describe fitted associations only.

Results use FastF1 3.10, scikit-learn 1.10 and SHAP 0.54. Small differences from the supplied report appear in the tree models. The table reflects this run. To test the supplied snapshot, install pytest and run `python -m pytest -q` before changing the study configuration.
