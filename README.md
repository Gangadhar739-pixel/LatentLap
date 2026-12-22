# LatentLap

## ML-Based Lap Energy-Efficiency Estimation from Formula 1 Telemetry

Open **Lap Efficiency** in the Streamlit sidebar to compare 198 Monza laps for cars 16 and 4 across 2024 and 2025. Start with laps 49 and 50 of car 16 in 2024. The first chicane and the full lap show opposite changes in mechanical work.

This page estimates positive mechanical demand using public telemetry and assumed vehicle parameters. Actual fuel and battery use are unknown. The separate Energy Estimation page studies recoverable braking energy.

**[Open the live dashboard](https://latentlap.streamlit.app/)** · **[Go straight to Lap Efficiency](https://latentlap.streamlit.app/Lap_Efficiency)**

The live app runs in your browser without installing anything.

## Run LatentLap on your computer

Install [Git](https://git-scm.com/downloads) and [Python 3.12](https://www.python.org/downloads/) first. On Linux, make sure your Python installation includes `venv`. Open a terminal in the folder where you want to save the project. Run the block for your operating system, one line at a time.

### Windows Command Prompt (cmd.exe)

```bat
git clone https://github.com/Gangadhar739-pixel/LatentLap.git
cd LatentLap
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m streamlit run Home.py
```

### macOS or Linux Terminal

```bash
git clone https://github.com/Gangadhar739-pixel/LatentLap.git
cd LatentLap
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run Home.py
```

Streamlit opens your browser automatically. If it doesn't, open the **Local URL** printed in the terminal, usually [http://localhost:8501](http://localhost:8501). Keep the terminal open while using the dashboard.

- **Check the setup.** Select **Lap Efficiency**, then choose 2024, car 16, reference lap 49 and comparison lap 50. You should see a time change of −0.006 s and a work change of +0.111 MJ.
- **Stop the app** with `Ctrl+C` in the terminal.
- **Run it again** by opening a terminal inside the downloaded `LatentLap` folder and repeating only the last line for your operating system.
- **Already downloaded the ZIP?** Extract it, open a terminal in the folder containing `Home.py`, and start at the third line of the relevant block.

The repository includes the Monza study results. No model training or API key is needed to view them. See [optional developer setup](#optional-developer-setup) for tests and AI features.

[Study design, reproducible pipeline, validation and limitations](docs/LAP_EFFICIENCY.md) · [Configuration](config.yaml) · [Model results](data/lap_work/metrics.csv)

---


**Formula 1 Inference & Intelligence**  
*What the timing screen doesn’t tell you.*

[![Live App](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://latentlap.streamlit.app/)

LatentLap is a Formula 1 analytics project built around a simple problem: some of the most interesting information in F1 is not public.

Rather than pretending otherwise, LatentLap starts from the timing, telemetry and results that **are** observable, derives carefully bounded signals from them, and keeps those signals separate from assumptions, optimisation outputs and predictions.

The project combines telemetry processing, performance fingerprinting, ERS inference, a constrained dynamic-programming optimiser, race-pace forecasting, reviewed race knowledge and provenance-constrained retrieval for natural-language explanation.

> **Core principle:** incomplete public observations → inference / reverse engineering → derived race information → analytics and comparison → prediction / optimisation → structured race knowledge → provenance-constrained retrieval → LLM explanation.

---

## Evidence first

LatentLap deliberately separates five different kinds of information:

| Evidence type | Meaning in LatentLap |
|---|---|
| **Observed** | Public timing, results and telemetry such as speed, throttle, brake, gear and RPM. |
| **Inferred** | Signals derived from observed data, including relative performance and ERS-behaviour proxies. |
| **Assumed** | Regulation constants, model coefficients and simplifications that must be supplied by the model. |
| **Optimised** | Theoretical outputs produced by the constrained ERS optimiser. |
| **Predicted** | Deterministic future relative-pace forecasts generated from historical fingerprints. |

Those categories are not interchangeable. In particular, LatentLap does **not** claim to recover private team telemetry, true battery state-of-charge, exact MGU-K deployment or a team’s real control strategy.

---

## What LatentLap does

### Race and season analysis

LatentLap processes 2026 Formula 1 session data into comparable performance fingerprints. The app exposes race-weekend pace, driver and team comparisons, teammate head-to-heads, straight-line and corner performance, finishing history, power-unit context and development timelines.

The primary pace signal is a driver’s lap-time gap to the fastest valid car in the same session. Speed deltas are derived relative to that session reference rather than treated as absolute car-performance measurements.

### ERS inference

Public F1 telemetry does not expose true battery SoC, exact recovered electrical energy or exact deployment. LatentLap therefore treats ERS analysis as an **inference problem**.

The fingerprinting layer uses observable braking and speed behaviour to build bounded proxy signals. For example, the braking-harvest signal compares kinetic-energy loss in usable braking zones with both a session reference and a theoretical segment opportunity. It represents apparent harvest aggressiveness relative to those references — **not measured electrical efficiency and not recovered MJ from the real car**.

Race-session ERS comparisons are intentionally restricted because representative race laps occur under different fuel loads, tyre states, traffic and track evolution. Qualifying-type sessions provide the cleaner comparative signal.

### Theoretical ERS optimisation

The ERS Explorer runs a Bellman dynamic-programming optimiser over a segmented lap.

The optimiser state includes battery state-of-charge and cumulative harvest budget. At each segment, it considers harvest/deploy actions while enforcing configured battery, harvest and power constraints. The objective uses modelled time benefit from deployment minus modelled time cost from harvesting.

That last sentence matters: the time-cost and time-benefit coefficients are **engineering heuristics**. The optimiser is therefore a constrained theoretical benchmark under explicit assumptions, not a reconstruction of a real team’s battery trace or secret deployment map.

When committed telemetry is available, the Explorer uses it as the observed lap input. If real telemetry is unavailable, the app can demonstrate the method on a synthetic circuit model and labels that fallback explicitly.

### Deterministic pace prediction

LatentLap predicts **relative pace**, not guaranteed finishing order.

For each driver, accepted historical fingerprints are weighted using circuit similarity, recency, regulation epoch, session type, fingerprint confidence and confirmed persistent-upgrade relevance. Qualifying-type forecasts can also use the inferred braking-harvest signal. Weighted historical dispersion is converted into an uncertainty band.

The saved prediction JSON is the source of truth. The language model can explain a stored prediction, but it cannot alter, re-rank or recompute it.

Incidents, safety cars, reliability, tactical strategy calls and other race events are outside the pace model unless explicitly represented in committed evidence.

LatentLap does not manufacture historical predictions for rounds where forecasts were never actually run and saved.

### Ask the Engineer

Ask the Engineer is the natural-language interface over LatentLap’s committed evidence. It is intentionally designed as a **RAG system**, not a generic F1 chatbot.

The retrieval layer decides what evidence a question actually needs, assembles only that context, and gives the language model a constrained explanation task. The model does not create new analytical numbers and does not become the source of truth simply because it can produce fluent prose.

If the available evidence is insufficient, the expected behaviour is to state that limitation instead of improvising an answer.

---

## RAG architecture

The RAG layer is one of the core engineering components of LatentLap. It is implemented in `analysis/llm.py` and is deliberately **query-aware, provenance-aware and fail-closed**.

### 1. Deterministic query routing

Before the LLM is called, Python classifies the question and identifies relevant entities. The router detects:

- named drivers, teams and circuits;
- methodology questions;
- race recaps and official-result questions;
- recent team/driver trend questions;
- season-wide improvement/decline questions;
- upgrade/development questions;
- raw-metric requests;
- race-by-race season chronology requests;
- explicitly exhaustive requests.

Driver codes, names, teams and circuit aliases are resolved deterministically. Driver/team identity is round-aware so substitutions and lineup changes are not left to model memory.

### 2. Multiple evidence stores, selected by intent

The retrieval layer can assemble context from several committed sources:

| Retrieval source | Used for |
|---|---|
| **Season digest** | Compact championship, pace, teammate, PU and upgrade context. |
| **Committed session fingerprints** | Named driver/team/circuit evidence and exact stored metrics. |
| **Approved race dossiers** | Reviewed weekend narrative, incidents, strategy, conditions and technical context. |
| **Deterministic dossier snapshots** | Session pace, official classification and stint context hydrated from the committed store. |
| **Season dossier chronology** | Race-by-race season-story questions. |
| **Recent deterministic trends** | Latest team/driver Q and R pace context. |
| **Season team-trend snapshot** | Python-computed early-vs-recent qualifying direction of change. |
| **Implementation-grounded methodology** | Technical explanations generated from the actual LatentLap algorithms and current constants. |
| **Saved prediction artifacts** | Grounded explanations of forecasts that have actually been run and committed. |

This is **selective retrieval**, not a full-context dump. For example, a pure methodology question can skip the season digest entirely; a named race-weekend question prioritises its approved dossier; raw session rows are used as fallback evidence or when the user explicitly asks for a metric.

### 3. Implementation-grounded methodology retrieval

Technical questions are not answered from generic LLM knowledge. A deterministic methodology router selects compact explanations tied to the current implementation, including:

- telemetry segmentation in `models/track.py`;
- performance and ERS-proxy construction in `models/fingerprint.py`;
- Bellman ERS optimisation in `models/optimizer.py`;
- weighted pace prediction in `analysis/predictor.py`;
- representative race/stint pace construction in `pipeline/race_pipeline.py`;
- current regulation/model constants from `config.py`.

Where possible, those blocks are populated from runtime constants rather than duplicated hand-written values. This reduces the chance of an explanation silently drifting away from the code.

### 4. Reviewed knowledge + provenance

External race context is stored in structured race dossiers under `data/race_dossiers/`. A dossier is eligible for retrieval only when:

```text
review_status == "approved"
```

Dossiers carry source references for externally reported context. Deterministic performance snapshots are hydrated from committed LatentLap artifacts instead of being manually invented inside the narrative.

`get_answer_sources()` builds the provenance list shown in the UI. Depending on the query, it can expose internal analytical sources, implementation files, committed fingerprints, the season digest and the source references attached to reviewed dossiers.

### 5. Strict grounding guardrails

The system prompt contains explicit rules designed around failure modes discovered during testing. Among them:

- answer only from the supplied `DATA` block;
- never fill missing 2026 facts from pretrained model memory;
- never calculate or invent a new analytical number;
- official race classification is the authority for winner, podium and finishing order;
- never infer race result from a representative pace ranking;
- never merge or hybridise driver identities;
- keep observed, inferred, assumed, optimised, predicted and externally reported evidence distinct;
- never claim an upgrade **caused** a pace change without explicit evidence;
- keep Q, SQ, S and R as distinct session/reference contexts;
- for ERS, never present inferred proxies as true battery SoC, exact harvest or exact deployment;
- when committed evidence is insufficient, say so explicitly.

The identity rules were added after testing exposed a real entity-resolution failure in a prediction explanation. That failure was fixed by supplying a deterministic canonical identity map for the relevant drivers rather than asking the LLM to infer names from three-letter codes.

### 6. Context budgeting and response control

Retrieval and generation are intentionally separated. Python determines the evidence first; Groq receives only the selected context plus a question-specific answer style.

Different query types receive different context and output budgets. Race recaps prioritise official classification and reviewed narrative; methodology questions prioritise implementation blocks; trend questions prioritise precomputed trend tables; detailed requests are allowed a larger response budget.

This keeps the RAG layer useful under constrained token budgets while avoiding the common failure mode of stuffing the entire project state into every prompt.

### 7. The LLM remains an explanation layer

The most important architectural boundary is simple:

```text
Python + committed artifacts establish facts
                 ↓
query-aware retrieval selects evidence
                 ↓
LLM explains that evidence
```

The LLM cannot mutate saved predictions, recompute rankings or overwrite deterministic analytics. In prediction explanations, the stored forecast remains the source of truth.

The current release therefore demonstrates practical RAG engineering around **retrieval routing, structured knowledge, provenance, context selection, deterministic entity resolution, implementation grounding, failure handling and LLM guardrails** — not merely prompt-writing around a large language model.

---

## The app

LatentLap has **seven navigable views**: Home plus six feature pages.

| Page | Purpose |
|---|---|
| **Home** | Project philosophy, season state, navigation and latest saved forecast preview. |
| **Predictions** | Saved qualifying / sprint / race-pace forecasts, uncertainty, weekend notes and grounded per-driver explanations. |
| **Race Analysis** | Session-level fingerprints and race-weekend performance analysis. |
| **Teams & Drivers** | Teammate comparisons, driver trends, straight-vs-corner analysis, corner profiles and power-unit views. |
| **Upgrades & News** | Reviewed development context, upgrade timelines, PU/ADUO state and race commentary. |
| **ERS Explorer** | Theoretical harvest/deploy optimisation with explicit observed / inferred / assumed / optimised separation. |
| **Ask the Engineer** | Query-aware RAG over committed LatentLap evidence, reviewed race knowledge and implementation-grounded methodology. |

The UI is designed so a casual F1 viewer can start with a question rather than with a model name, while the methodology remains available for deeper inspection.

---

## Data and architecture

```text
Public F1 timing / telemetry / results
        │
        ▼
fetcher.py
        │
        ├── committed telemetry extracts
        ▼
models/track.py
        │  throttle/brake-based lap segmentation
        ▼
models/fingerprint.py
        │  relative pace + speed deltas + ERS-behaviour proxies
        ▼
data/race_store.py  ───────────────► store/
        │                               │
        │                               ├── session fingerprints
        │                               ├── telemetry extracts
        │                               ├── saved predictions
        │                               └── season digest
        │
        ├────────► analysis/predictor.py
        │              deterministic relative-pace forecasts
        │
        ├────────► models/optimizer.py
        │              theoretical ERS strategy
        │
        └────────► data/race_knowledge.py
                       deterministic weekend snapshots
                       + approved race dossiers
                                │
                                ▼
                         analysis/llm.py
                    query-aware retrieval + provenance
                    + grounded Groq explanation
                                │
                                ▼
                         Streamlit application
```

The separation is intentional: deterministic Python and committed data establish analytical facts; the RAG layer selects evidence; the LLM explains it.

---

## Race knowledge and provenance

LatentLap stores one structured dossier per completed race weekend under `data/race_dossiers/`.

A dossier can contain weekend summaries, session progression, key moments, selective driver/team insights, strategy and conditions, technical context, a deterministic performance snapshot, prediction review, knowledge limits and source references.

Only dossiers with `review_status == "approved"` are eligible for Ask the Engineer retrieval.

Deterministic performance snapshots are hydrated from the committed session store rather than hand-written into the narrative. This helps keep calculated metrics separate from reported context.

Prediction provenance is also time-aware: information learned later in a weekend should not be presented as though it was known when an earlier forecast was saved.

---

## A useful engineering failure: the corner-delta problem

One of the most important fixes in LatentLap came from a result that looked plausible enough to ship but did not survive interrogation.

An early corner-performance ranking placed Audi — roughly the seventh-fastest car by lap-time pace in the investigated sample — at the top of the corner ranking. The underlying problem had two parts.

First, the original loader constructed each driver’s distance axis by integrating their own speed trace. Small errors accumulated along the lap, causing fixed-distance corner windows to represent slightly different pieces of track for different cars. In one Silverstone investigation, the drift reached roughly 56 metres across the field.

Second, the original corner-delta calculation used a first-order time-ratio approximation that exaggerated slow outliers.

The fix switched the telemetry path to the track-aligned distance generated by FastF1 telemetry interpolation, replaced the approximation with exact distance-over-time mean speed, and aggregated segment deltas with a median rather than a mean. In the validation sample, the worst corner-delta outlier fell from about -80.8 km/h to -23.8 km/h and the corner ranking’s agreement with overall pace improved substantially.

A limitation still remains: the current corner detector is based on throttle and brake behaviour rather than X/Y track geometry. Flat-out corners can therefore be classified as straights, and cars braking at materially different locations are compared imperfectly. Extreme corner deltas are suppressed in the UI rather than presented as trustworthy facts. Geometric corner detection is a future improvement, not hidden inside the current release.

---

## Prediction integrity

A few design rules are intentionally strict:

- **Saved deterministic predictions are authoritative.** The LLM only explains them.
- **Pace ranking is not finishing order.** Race outcomes require official classification evidence.
- **Driver identity is round-aware.** Temporary substitutions and team changes are resolved deterministically.
- **Upgrade context is not causal proof.** An upgrade arriving during a faster weekend does not by itself prove the upgrade caused the improvement.
- **Sprint and Grand Prix sessions are distinct contexts.** Q, SQ, S and R are not casually mixed or subtracted as though they were identical measurements.
- **Missing evidence stays missing.** LatentLap prefers an explicit limitation over unsupported 2026 model-memory filling.

---

## Optional developer setup

After the first run, stop Streamlit and activate the environment from the project folder. This makes the `python` commands later in this README use the project dependencies.

- Windows Command Prompt uses `.venv\Scripts\activate.bat`.
- macOS and Linux use `source .venv/bin/activate`.

To run the automated tests, use these commands in the activated environment.

```bash
python -m pip install pytest
python -m pytest -q
```

The committed `store/` contains the derived artifacts needed for the deployed analytical views. FastF1 is used when pulling or rebuilding session telemetry locally.

### Optional AI features

Ask the Engineer and prediction explanations require a Groq API key.

Create `.streamlit/secrets.toml` locally:

```toml
GROQ_API_KEY = "your_key_here"
```

`secrets.toml` is gitignored. Without the key, the deterministic analytics remain available and the AI entry points disable cleanly.

The default model is configured in `analysis/llm.py`.

---

## Weekend workflow

A typical completed-weekend refresh is:

```bash
# Build qualifying fingerprints for one circuit
python run.py pipeline italy

# Build race fingerprints
python run.py race italy

# Refresh commit-sized telemetry extracts
python run.py extract-telemetry italy

# Generate and save the next forecast when appropriate
python run.py predict madrid

# Rebuild compact season context used by AI features
python run.py build-digest

# Compare a saved forecast with the eventual result
python run.py compare italy
```

Sprint weekends automatically use the corresponding SQ / S paths where configured.

After generation, inspect the new artifacts before committing them. Race dossiers are reviewed separately and should only be marked approved after their narrative and provenance have been checked.

---

## Command reference

| Command | Purpose |
|---|---|
| `pipeline <circuit>` | Process qualifying fingerprints; sprint qualifying is included where configured. |
| `race <circuit>` | Process race fingerprints; sprint race is included where configured. |
| `predict <circuit>` | Generate deterministic saved pace forecasts. |
| `extract-telemetry [circuit]` | Build commit-sized telemetry extracts from local FastF1 data. |
| `build-digest` | Refresh the compact committed season digest. |
| `compare <circuit>` | Compare a saved forecast with post-event actual data. |
| `store` | Print the current committed race-store summary. |
| `test` | Run the lightweight optimiser validation path. |
| `viz [chart]` | Regenerate optional static visualisations. |

---

## Project structure

```text
Home.py                         Streamlit entry point
pages/                          public application pages
app/
  ui.py                         shared LatentLap UI system
  charts.py                     Plotly visualisations
  data_loader.py                cached loading and display helpers
models/
  track.py                      telemetry segmentation
  fingerprint.py                performance + ERS proxy construction
  optimizer.py                  constrained Bellman ERS optimiser
analysis/
  predictor.py                  deterministic relative-pace forecasting
  prediction_store.py           saved prediction I/O
  compare.py                    post-event forecast comparison
  llm.py                        query-aware RAG + Groq explanation layer
data/
  race_store.py                 committed session-store access
  race_knowledge.py             approved dossier + deterministic snapshot access
  race_dossiers/                reviewed race-weekend knowledge
  upgrade_history.py            canonical development history
pipeline/
  race_pipeline.py              session processing pipeline
fetcher.py                      FastF1 telemetry acquisition / extracts
config.py                       season, regulations, lineups and model configuration
run.py                          CLI entry point
store/                          committed fingerprints, telemetry, predictions, digest
viz/                            optional standalone visualisation scripts
```

---

## Known limitations

LatentLap is explicit about the boundaries of the current release.

**ERS is inferred, not directly observed.** Public data does not expose true battery SoC, exact recovered energy or exact deployment. ERS fingerprint fields are proxy signals derived from observable behaviour.

**The optimiser is theoretical.** Its state constraints are explicit, but its time benefit/cost coefficients are modelling assumptions. Its SoC trace is an internal model state, not hidden team telemetry.

**Race-lap comparability is limited.** Fuel load, tyre compound, traffic, management and track evolution make representative race laps unsuitable for some cross-driver telemetry comparisons. Race pace is treated more conservatively than qualifying telemetry.

**Corner detection is not geometric yet.** The current throttle/brake segmentation misses some flat-out geometry and fixed windows can compare cars imperfectly when braking points differ.

**Straight-line speed is not an ICE dyno measurement.** The signal contains the combined effect of power-unit output, aero drag, setup and other vehicle factors.

**Predictions are relative-pace models.** They do not attempt to predict every stochastic race event.

**The LLM is an explanation layer.** Retrieval constraints, provenance and explicit guardrails materially reduce unsupported answers, but generated language should still be checked against the displayed deterministic evidence for high-confidence use.

---

## Tech stack

- **Python**
- **FastF1** for Formula 1 timing and telemetry access
- **Pandas / NumPy** for data processing
- **Streamlit** for the application
- **Plotly** for interactive visualisation
- **Groq / GPT-OSS-120B** for grounded natural-language explanation
- **Custom query-aware RAG** over committed analytics, reviewed race dossiers and implementation-grounded methodology

---

## Project status

LatentLap is an actively developed 2026 Formula 1 inference and analytics project. The current public release focuses on transparent inference, deterministic pace analysis, ERS exploration, saved predictions and grounded explanation.

Future work is evaluated separately from the release branch; speculative modelling ideas are not presented as implemented features.

---

## Disclaimer

LatentLap is an independent analytics project and is not affiliated with Formula 1, the FIA, any Formula 1 team, FastF1 or Groq. Formula 1 team and event names are used only to describe publicly available motorsport data and analysis.

---

## Energy ML Upgrade (Random Forest & XGBoost)

LatentLap includes an additive **Lap Energy Efficiency Estimation** module (`energy/`, `pages/7_Energy_Estimation.py`) built alongside the original 2026 analytics and ERS Explorer without altering existing pages or models.

### What it adds

- **Controlled Historical FastF1 Collection (`energy/data_collector.py`):** Discovers telemetry-compatible seasons (`2018`–present), events, and sessions; supports incremental downloads with duplicate prevention (`data/energy/raw/manifest.json`), weather extraction, and raw/processed Parquet separation (`data/energy/raw/` vs `data/energy/processed/`). Never auto-downloads all seasons on launch.
- **Physics Energy Calculator (`energy/energy_calculator.py`):** Computes sample-level kinematics, discrete braking events, kinetic energy loss ($\Delta\text{KE} = \frac{1}{2}m(v_{\text{before}}^2 - v_{\text{after}}^2)$), MGU-K harvest power caps, and the physics-derived target proxy `estimated_recoverable_energy_kj` under configurable mass and recovery-efficiency assumptions.
- **Non-Leaky Feature Engineering (`energy/feature_engineering.py`, `energy/preprocessing.py`):** Extracts lap-level speed, throttle, brake, acceleration/deceleration, gear/RPM, track-segment, and weather features while excluding direct $\Delta\text{KE}$ target terms.
- **Random Forest & XGBoost Pipeline (`energy/train.py`, `energy/predict.py`, `energy/evaluate.py`):** Trains `RandomForestRegressor` and `XGBRegressor` with grouped event/season validation (`GroupShuffleSplit` / `GroupKFold`), evaluates MAE, MSE, RMSE, and R² against a simplified macro physics baseline, and persists artifacts under `models/energy/`.
- **Energy Estimation Dashboard (`pages/7_Energy_Estimation.py`):** Interactive Plotly telemetry traces, track-segment energy breakdowns, lap/driver comparisons, ML evaluation & feature importance charts, single-lap estimator, and a controlled data-collection & training studio.

### Commands

```powershell
# Discover compatible seasons and events (no download)
python scripts/collect_f1_data.py --discover-only --seasons 2024 2025

# Collect FastF1 telemetry incrementally
python scripts/collect_f1_data.py --seasons 2024 2025 --sessions Q R --max-laps 1

# Train Random Forest & XGBoost models (add --include-extracts to include 2026 extracts)
python scripts/train_energy_models.py --rebuild-features

# Evaluate saved models
python scripts/evaluate_energy_models.py

# Run Energy ML test suite
python -m pytest tests/ -v
```

### Additional documentation & known limitations

- See [ENERGY_METHODOLOGY.md](docs/ENERGY_METHODOLOGY.md) and [ENERGY_MODEL_REPORT.md](docs/ENERGY_MODEL_REPORT.md).
- **Important scientific limitation:** FastF1 public telemetry does not expose true battery state-of-charge, exact MGU-K electrical deployment, or measured recovered energy. `estimated_recoverable_energy_kj` is a transparent physics-derived proxy, and the ML models learn to predict that physics proxy — not private F1 team battery strategies.


## UI design system

Use Python 3.12 and Streamlit 1.49 or newer. Run `python -m streamlit run Home.py` from the repo root. The entry point groups the nine routes and keeps the existing URLs. The overview is in `app/overview.py`. Each analysis page retains its own filters.

- **Theme.** `.streamlit/config.toml` sets the light canvas (#F4F6FA), white surfaces, graphite sidebar (#1B2333), navy text (#1B2A41) and red accent (#D4202A).
- **Components.** `app/ui.py` loads `app/theme.css`. Use the shared header and section helpers and native Streamlit metrics. The main column is capped at 1280 px. The comparison cards and selectors reflow into pairs on narrow screens.
- **Typography.** Titillium Web for headings, Inter for labels and IBM Plex Mono for numeric cards. Local system fonts take over when Google Fonts is unavailable.
- **Charts.** `app/plotly_theme.py` supplies the white surface, grid, series palette, hover labels and chart renderer. Preserve units and signed values when styling charts. The comparison uses position around zero as well as colour.
- **Checks.** Run `python -m pytest -q` and compare the overview and lap comparison at 1366 px and 390 px. For Monza 2024 car 16, laps 49 to 50, expect −0.006 s and +0.111 MJ. Missing standings show a dash.
