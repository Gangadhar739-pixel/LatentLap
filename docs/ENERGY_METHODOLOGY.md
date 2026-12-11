# LatentLap Energy Estimation Methodology

## 1. Scientific Scope & Evidence Separation

Formula 1 public timing and FastF1 telemetry **do not expose**:
- Actual high-voltage battery state-of-charge (SoC)
- Exact MGU-K electrical deployment traces
- Exact recovered electrical energy (MJ/kJ)
- Private team energy-management control maps

LatentLap therefore separates four evidence layers across all energy modules and UI views:

1. **Observed Telemetry:** Public FastF1 channels (`Speed`, `Throttle`, `Brake`, `Gear`, `RPM`, `Distance`, `RelativeDistance`, `Time`, `LapTime`, and `Weather` where published).
2. **Assumptions:** Explicit physical constants configured by the user or `config.py` (`car_mass_kg`, `recovery_efficiency`, `mguk_max_harvest_kw`, braking detection thresholds).
3. **Physics-Based Estimates:** Kinetic energy loss and recoverable braking energy proxies computed deterministically in `energy/energy_calculator.py`.
4. **ML-Predicted Values:** `RandomForestRegressor` and `XGBRegressor` predictions trained to estimate the physics-derived proxy `estimated_recoverable_energy_kj` from non-leaky lap-level features.

---

## 2. Historical Telemetry Availability (FastF1)

- **Compatible telemetry seasons:** `2018` through the current season (`MIN_TELEMETRY_SEASON = 2018`).
- Pre-2018 seasons may have historical schedules and race classifications via Ergast/FastF1, but lack consistent high-frequency car telemetry (`Speed`, `Throttle`, `Brake`, `RPM`, `Gear`).
- `energy/data_collector.py` discovers seasons, events, and sessions dynamically, skips future or unpublished sessions, avoids duplicate downloads via `data/energy/raw/manifest.json`, and never auto-downloads all seasons on app launch.

---

## 3. Physics Equations & Assumptions

### Unit Conversion
$$v_{\text{m/s}} = \frac{v_{\text{km/h}}}{3.6}$$

### Kinetic Energy
$$\text{KE} = \frac{1}{2} m v^2 \quad [\text{J}]$$
$$\text{KE}_{\text{kJ}} = \frac{\text{KE}}{1000}$$

### Braking Event Energy Loss
For each contiguous braking zone where `Brake >= brake_threshold` (default `0.25`), duration $\ge 0.15\text{ s}$, and speed drop $\ge 10\text{ km/h}$:
$$\Delta \text{KE}_{\text{event}} = \frac{1}{2} m \left(v_{\text{before}}^2 - v_{\text{after}}^2\right) \times 10^{-3} \quad [\text{kJ}]$$

### MGU-K Power Cap & Recoverable Energy Proxy
$$E_{\text{cap, event}} = P_{\text{MGU-K, max}} \times \Delta t_{\text{brake}} \quad [\text{kJ}]$$
$$\text{estimated\_recoverable\_energy\_kj}_{\text{event}} = \min\left(\Delta \text{KE}_{\text{event}} \times \eta_{\text{recovery}},\; E_{\text{cap, event}}\right)$$

Default assumptions (`EnergyAssumptions`):
- `car_mass_kg = 805.0` (from `config.REGS["car_mass_kg"]`, configurable `740–920 kg`)
- `recovery_efficiency = 0.65` (configurable `0.20–0.90`)
- `mguk_max_harvest_kw = 350.0` (configurable `120–400 kW`; 2026 regs = 350 kW, 2018–2025 = 120 kW)

Lap-level target:
$$\text{estimated\_recoverable\_energy\_kj} = \sum_{\text{events}} \text{estimated\_recoverable\_energy\_kj}_{\text{event}}$$

---

## 4. Non-Leaky ML Feature Engineering

To prevent target leakage, `energy/feature_engineering.py` excludes `total_braking_ke_loss_kj`, per-event $\Delta\text{KE}$, and `v_before^2 - v_after^2` from `ALL_ML_FEATURES`. Models receive only summary kinematics, driver inputs, drivetrain stats, track segment proportions, weather, and categorical context (`session_type`, `circuit`, `team`).

---

## 5. Validation & Baseline Comparison

- Correlated laps from the same event/session are never randomly split across train and test.
- `grouped_train_test_split` uses `GroupShuffleSplit` grouped by `event_id` (or `season` when $\ge 3$ seasons exist).
- Optional hyperparameter tuning uses `GroupKFold` cross-validation.
- Both Random Forest and XGBoost are benchmarked against:
  1. **Macro Physics Baseline** (`macro_physics_baseline_kj`, a simplified non-segmented p90-to-p10 swing estimate)
  2. **Mean Baseline** (training-set target mean)
