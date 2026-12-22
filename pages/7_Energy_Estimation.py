"""pages/7_Energy_Estimation.py — LatentLap · ML-based F1 Lap Energy Efficiency Estimation."""

from __future__ import annotations

import os
import sys

import pandas as pd
import streamlit as st

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app.ui import inject_global_css, page_header, section_header
from config import CIRCUITS, REGS
from energy.charts import (
    driver_energy_comparison_chart,
    error_distribution_chart,
    feature_importance_chart,
    lap_energy_comparison_chart,
    model_performance_comparison_chart,
    model_predictions_scatter_chart,
    segment_energy_chart,
    telemetry_brake_distance_chart,
    telemetry_speed_distance_chart,
    telemetry_throttle_distance_chart,
)
from energy.data_collector import (
    collect_historical_seasons,
    discover_compatible_seasons,
    load_all_raw_telemetry,
    load_committed_extracts_features,
    load_manifest,
    load_processed_features,
    rebuild_processed_features,
)
from energy.energy_calculator import EnergyAssumptions, compute_lap_energy_profile
from energy.evaluate import evaluate_saved_models
from energy.feature_engineering import extract_lap_features
from energy.predict import predict_lap_energy
from energy.train import train_energy_models
from fetcher import load_telemetry_extract


st.set_page_config(
    page_title="Energy Estimation — LatentLap",
    page_icon="🔋",
    layout="wide",
)
inject_global_css()
st.markdown("[Compare mechanical work and lap time →](/Lap_Efficiency)")

page_header(
    "Physics & Machine Learning",
    "Lap Energy Efficiency Estimation",
    "Estimate kinetic energy loss and recoverable braking energy proxies using FastF1 telemetry, explicit physics assumptions, Random Forest, and XGBoost.",
)

# Evidence separation banner matching LatentLap philosophy
with st.container(border=True):
    c1, c2, c3, c4 = st.columns(4, gap="medium")
    with c1:
        st.markdown("**Observed Telemetry**")
        st.caption("Public FastF1 Speed, Throttle, Brake, Gear, RPM, Distance, Time, and Weather.")
    with c2:
        st.markdown("**Physics Estimate**")
        st.caption("Braking ΔKE = ½m(v_before² − v_after²) and recoverable energy proxy (`estimated_recoverable_energy_kj`).")
    with c3:
        st.markdown("**ML Predicted**")
        st.caption("Random Forest & XGBoost predictions of the physics proxy from non-leaky telemetry features.")
    with c4:
        st.markdown("**Assumptions & Limits**")
        st.caption("Public telemetry has no real battery SoC or exact MGU-K recovery; estimates depend on mass & efficiency.")


@st.cache_data(ttl=30)
def _load_available_lap_catalog() -> tuple[pd.DataFrame, str]:
    """Load processed historical laps if available, else fall back to committed 2026 extracts."""
    proc = load_processed_features()
    if proc is not None and not proc.empty:
        return proc, "Processed Energy Dataset (data/energy/processed)"
    extracts = load_committed_extracts_features()
    if extracts is not None and not extracts.empty:
        return extracts, "Committed 2026 Telemetry Extracts (store/telemetry)"
    return pd.DataFrame(), "None"


def _load_sample_telemetry_for_row(row: pd.Series) -> pd.DataFrame:
    """Load sample-level telemetry for one selected lap row."""
    src = str(row.get("data_source", ""))
    circuit = str(row.get("circuit", ""))
    sess = str(row.get("session_type", "Q"))
    season = int(row.get("season", 2026) or 2026)
    driver = str(row.get("driver", ""))
    lap_num = int(row.get("lap_number", 1) or 1)

    if src == "CommittedExtract":
        df = load_telemetry_extract(circuit, sess, year=season)
        if df is not None and not df.empty:
            return df

    raw_df = load_all_raw_telemetry()
    if not raw_df.empty:
        mask = (
            (raw_df["season"] == season)
            & (raw_df["circuit"] == circuit)
            & (raw_df["session_type"] == sess)
            & (raw_df["driver"] == driver)
            & (raw_df["lap_number"] == lap_num)
        )
        matched = raw_df[mask]
        if not matched.empty:
            return matched.reset_index(drop=True)

    # Fallback to committed extract if circuit/session exists there
    df = load_telemetry_extract(circuit, sess, year=season)
    return df if df is not None else pd.DataFrame()


# Sidebar physics assumptions
with st.sidebar:
    st.markdown("### Physics Assumptions")
    mass_kg = st.slider(
        "Vehicle mass (kg)",
        min_value=740.0,
        max_value=920.0,
        value=float(REGS.get("car_mass_kg", 805.0)),
        step=5.0,
        help="Used in KE = 0.5 * m * v^2. 2026 baseline is ~805 kg (excl. fuel variation).",
    )
    recovery_eff = st.slider(
        "Recovery efficiency",
        min_value=0.20,
        max_value=0.90,
        value=0.65,
        step=0.05,
        help="Assumed mechanical-to-electrical conversion fraction during braking.",
    )
    mguk_kw = st.slider(
        "MGU-K harvest cap (kW)",
        min_value=120.0,
        max_value=400.0,
        value=float(REGS.get("mgu_k_max_harvest_kw", 350.0)),
        step=10.0,
        help="350 kW for 2026 regulations; 120 kW for 2018–2025 MGU-K era.",
    )

assumptions = EnergyAssumptions(
    car_mass_kg=mass_kg,
    recovery_efficiency=recovery_eff,
    mguk_max_harvest_kw=mguk_kw,
)

catalog_df, catalog_source = _load_available_lap_catalog()
eval_report = evaluate_saved_models()
model_statuses = eval_report["status"]

tab_analysis, tab_ml, tab_collect = st.tabs(
    [
        "Telemetry & Energy Analysis",
        "ML Predictions & Evaluation",
        "Data Collection & Training",
    ]
)

# =====================================================================
# TAB 1: TELEMETRY & ENERGY ANALYSIS
# =====================================================================
with tab_analysis:
    if catalog_df.empty:
        st.info(
            "No telemetry laps found yet. Go to the **Data Collection & Training** tab "
            "or run `python scripts/collect_f1_data.py --seasons 2024 --sessions Q R`."
        )
    else:
        st.caption(f"Active lap catalog source: **{catalog_source}** ({len(catalog_df)} laps available)")

        f1, f2, f3, f4, f5, f6, f7 = st.columns(7)
        seasons_avail = sorted(catalog_df["season"].dropna().astype(int).unique().tolist(), reverse=True)
        sel_season = f1.selectbox("Season", seasons_avail, index=0)
        df_s = catalog_df[catalog_df["season"].astype(int) == sel_season]

        gps_avail = sorted(df_s["event_name"].dropna().astype(str).unique().tolist())
        sel_gp = f2.selectbox("Grand Prix", gps_avail)
        df_gp = df_s[df_s["event_name"].astype(str) == sel_gp]

        circuits_avail = sorted(df_gp["circuit"].dropna().astype(str).unique().tolist())
        sel_circuit = f3.selectbox("Circuit", circuits_avail)
        df_c = df_gp[df_gp["circuit"].astype(str) == sel_circuit]

        sessions_avail = sorted(df_c["session_type"].dropna().astype(str).unique().tolist())
        sel_session = f4.selectbox("Session", sessions_avail)
        df_sess = df_c[df_c["session_type"].astype(str) == sel_session]

        drivers_avail = sorted(df_sess["driver"].dropna().astype(str).unique().tolist())
        sel_driver = f5.selectbox("Driver", drivers_avail)
        df_drv = df_sess[df_sess["driver"].astype(str) == sel_driver]

        laps_avail = sorted(df_drv["lap_number"].dropna().astype(int).unique().tolist())
        sel_lap = f6.selectbox("Lap", laps_avail)
        df_lap = df_drv[df_drv["lap_number"].astype(int) == sel_lap]

        sel_ml_model = f7.selectbox("ML Model", ["Compare Both", "Random Forest", "XGBoost"])

        selected_row = df_lap.iloc[0]
        raw_lap_df = _load_sample_telemetry_for_row(selected_row)

        if raw_lap_df.empty:
            st.warning("Sample-level telemetry trace is not available on disk for this lap.")
        else:
            profile = compute_lap_energy_profile(raw_lap_df, assumptions=assumptions)
            summary = profile["summary"]
            kin_df = profile["kinematics"]
            events = profile["events"]
            segments_df = profile["segments"]

            # Live ML prediction on selected lap
            feat_record = extract_lap_features(
                raw_lap_df,
                meta=selected_row.to_dict(),
                assumptions=assumptions,
            )
            feat_one_df = pd.DataFrame([feat_record])

            requested_models = (
                ["random_forest", "xgboost"]
                if sel_ml_model == "Compare Both"
                else (["random_forest"] if sel_ml_model == "Random Forest" else ["xgboost"])
            )
            pred_out = predict_lap_energy(feat_one_df, model_names=requested_models)

            section_header(
                "Lap Energy Summary",
                f"{sel_season} {sel_circuit} · {sel_session} · {sel_driver} Lap {sel_lap}",
                "Physics estimates are derived from observable braking deceleration under your sidebar assumptions. ML predictions come from saved Random Forest / XGBoost models when trained.",
            )

            m1, m2, m3, m4, m5, m6 = st.columns(6)
            m1.metric("Braking KE Loss [Physics]", f"{summary['total_braking_ke_loss_kj']:.1f} kJ")
            m2.metric("Recoverable Proxy [Physics]", f"{summary['estimated_recoverable_energy_kj']:.1f} kJ")
            m3.metric("Recovery Potential", f"{summary['energy_recovery_potential_pct']:.1f}%")
            m4.metric("Braking Events", f"{summary['braking_event_count']}")
            m5.metric("Energy / Lap (MJ)", f"{summary['estimated_recoverable_energy_kj'] / 1000.0:.3f} MJ")

            rf_val = pred_out["predictions"].get("random_forest")
            xgb_val = pred_out["predictions"].get("xgboost")
            if sel_ml_model == "Random Forest":
                m6.metric("RF Prediction [ML]", f"{rf_val[0]:.1f} kJ" if rf_val is not None else "Untrained")
            elif sel_ml_model == "XGBoost":
                m6.metric("XGB Prediction [ML]", f"{xgb_val[0]:.1f} kJ" if xgb_val is not None else "Untrained")
            else:
                if rf_val is not None and xgb_val is not None:
                    m6.metric("ML Avg (RF / XGB)", f"{0.5 * (rf_val[0] + xgb_val[0]):.1f} kJ")
                elif rf_val is not None:
                    m6.metric("RF Prediction [ML]", f"{rf_val[0]:.1f} kJ")
                elif xgb_val is not None:
                    m6.metric("XGB Prediction [ML]", f"{xgb_val[0]:.1f} kJ")
                else:
                    m6.metric("ML Prediction", "Untrained")

            # Telemetry traces
            section_header("Observed Telemetry", "Speed, Throttle & Brake Traces")
            st.plotly_chart(
                telemetry_speed_distance_chart(kin_df, events=events, title_prefix=f"{sel_driver} — "),
                use_container_width=True,
            )
            t_col1, t_col2 = st.columns(2)
            with t_col1:
                st.plotly_chart(
                    telemetry_throttle_distance_chart(kin_df, title_prefix=f"{sel_driver} — "),
                    use_container_width=True,
                )
            with t_col2:
                st.plotly_chart(
                    telemetry_brake_distance_chart(kin_df, title_prefix=f"{sel_driver} — "),
                    use_container_width=True,
                )

            # Segment energy & braking table
            section_header("Track Energy Breakdown", "Estimated Energy by Segment & Braking Zone")
            st.plotly_chart(segment_energy_chart(segments_df), use_container_width=True)

            if events:
                with st.expander("Detected Braking Events (Physics Breakdown)"):
                    st.dataframe(
                        pd.DataFrame([e.to_dict() for e in events])[
                            [
                                "event_index",
                                "d_start_m",
                                "d_end_m",
                                "braking_distance_m",
                                "braking_duration_s",
                                "v_before_kph",
                                "v_after_kph",
                                "decel_max_ms2",
                                "braking_ke_loss_kj",
                                "mguk_power_cap_kj",
                                "estimated_recoverable_energy_kj",
                            ]
                        ],
                        use_container_width=True,
                        hide_index=True,
                    )

            # Cross-lap and cross-driver comparisons
            section_header("Comparisons", "Lap-by-Lap & Driver Energy Comparison")
            c_left, c_right = st.columns(2)
            with c_left:
                st.plotly_chart(
                    lap_energy_comparison_chart(df_sess if len(df_sess) > 1 else df_s),
                    use_container_width=True,
                )
            with c_right:
                comp_scope = df_sess if df_sess["driver"].nunique() > 1 else df_s
                st.plotly_chart(driver_energy_comparison_chart(comp_scope), use_container_width=True)


# =====================================================================
# TAB 2: ML PREDICTIONS & MODEL EVALUATION
# =====================================================================
with tab_ml:
    section_header(
        "Model Status & Validation",
        "Random Forest & XGBoost Energy Models",
        "Models predict the physics-derived proxy `estimated_recoverable_energy_kj` using grouped event/season validation to prevent telemetry leakage.",
    )

    st_cols = st.columns(2)
    for col, key in zip(st_cols, ("random_forest", "xgboost")):
        info = model_statuses[key]
        state = info["status"].upper()
        with col:
            with st.container(border=True):
                st.markdown(f"### {info['label']} · `{state}`")
                if info["status"] == "trained" and info["metrics"]:
                    m = info["metrics"]
                    st.write(
                        f"**MAE:** {m['mae']:.3f} kJ · **RMSE:** {m['rmse']:.3f} kJ · **R²:** {m['r2']:.4f}"
                    )
                    st.caption(
                        f"Version {info.get('version') or '—'} · Trained at {info.get('trained_at') or '—'}"
                    )
                elif info["status"] == "unavailable":
                    st.error(f"Model unavailable: {info.get('error')}")
                else:
                    st.warning(
                        f"{info['label']} has not been trained yet. Train in the "
                        "**Data Collection & Training** tab or run `python scripts/train_energy_models.py`."
                    )

    metrics = eval_report.get("metrics") or {}
    metadata = eval_report.get("metadata") or {}
    eval_df = eval_report.get("predictions_df")

    if not metrics:
        st.info(
            "No saved evaluation artifacts exist yet. Once you collect data (or include committed 2026 extracts) "
            "and train the models, full MAE / RMSE / R² comparisons, residual plots, and feature importances will appear here."
        )
    else:
        ev1, ev2, ev3, ev4 = st.columns(4)
        ev1.metric("Train Samples", metrics.get("train_samples", 0))
        ev2.metric("Test Samples", metrics.get("test_samples", 0))
        ev3.metric("Model Version", metadata.get("model_version", "—"))
        ev4.metric("Validation", metrics.get("validation_approach", "—").split(" ")[0])
        st.caption(f"Full validation split: `{metrics.get('validation_approach', '—')}` · Trained: `{metadata.get('trained_at', '—')}`")

        # Metrics table comparing RF, XGBoost, Physics Baseline, Mean Baseline
        table_rows = []
        for k, lbl in (("random_forest", "Random Forest"), ("xgboost", "XGBoost")):
            if k in metrics.get("models", {}):
                m = metrics["models"][k]
                table_rows.append({"Model": lbl, "Type": "ML Model", **m})
        for k, lbl in (("physics_baseline", "Macro Physics Baseline"), ("mean_baseline", "Mean Baseline")):
            if k in metrics.get("baselines", {}):
                m = metrics["baselines"][k]
                table_rows.append({"Model": lbl, "Type": "Baseline", **m})
        if table_rows:
            st.dataframe(pd.DataFrame(table_rows), use_container_width=True, hide_index=True)

        # Charts: performance comparison + error distribution
        p1, p2 = st.columns(2)
        with p1:
            st.plotly_chart(model_performance_comparison_chart(metrics), use_container_width=True)
        with p2:
            if eval_df is not None and not eval_df.empty:
                st.plotly_chart(error_distribution_chart(eval_df), use_container_width=True)

        # RF & XGBoost scatter plots
        if eval_df is not None and not eval_df.empty:
            s1, s2 = st.columns(2)
            with s1:
                if "random_forest_pred_kj" in eval_df.columns:
                    st.plotly_chart(
                        model_predictions_scatter_chart(eval_df, "random_forest", "Random Forest", "#65baff"),
                        use_container_width=True,
                    )
            with s2:
                if "xgboost_pred_kj" in eval_df.columns:
                    st.plotly_chart(
                        model_predictions_scatter_chart(eval_df, "xgboost", "XGBoost", "#e10600"),
                        use_container_width=True,
                    )

        # Feature importance
        fi = eval_report.get("feature_importances", {})
        fi1, fi2 = st.columns(2)
        with fi1:
            if fi.get("random_forest"):
                st.plotly_chart(
                    feature_importance_chart(fi["random_forest"], "Random Forest", "#65baff"),
                    use_container_width=True,
                )
        with fi2:
            if fi.get("xgboost"):
                st.plotly_chart(
                    feature_importance_chart(fi["xgboost"], "XGBoost", "#e10600"),
                    use_container_width=True,
                )

    # Single-lap estimator section
    section_header("Lap Energy Estimator", "Run Trained Models on Any Available Lap")
    if catalog_df.empty:
        st.info("No laps available to estimate.")
    else:
        lap_labels = [
            f"{int(r.season)} {r.circuit} [{r.session_type}] · {r.driver} Lap {int(r.lap_number)}"
            for r in catalog_df.itertuples()
        ]
        chosen_idx = st.selectbox("Select lap for estimation", range(len(lap_labels)), format_func=lambda i: lap_labels[i])
        chosen_row = catalog_df.iloc[[chosen_idx]]
        pred_result = predict_lap_energy(chosen_row)

        r1, r2, r3 = st.columns(3)
        r1.metric(
            "Physics Proxy Target",
            f"{float(chosen_row['estimated_recoverable_energy_kj'].iloc[0]):.2f} kJ",
        )
        rf_p = pred_result["predictions"].get("random_forest")
        xgb_p = pred_result["predictions"].get("xgboost")
        r2.metric(
            "Random Forest Prediction",
            f"{rf_p[0]:.2f} kJ" if rf_p is not None else "Untrained",
        )
        r3.metric(
            "XGBoost Prediction",
            f"{xgb_p[0]:.2f} kJ" if xgb_p is not None else "Untrained",
        )
        for model_name, err_msg in pred_result["errors"].items():
            st.warning(f"{model_name}: {err_msg}")


# =====================================================================
# TAB 3: CONTROLLED DATA COLLECTION & MODEL TRAINING
# =====================================================================
with tab_collect:
    section_header(
        "FastF1 Historical Collection",
        "Controlled Telemetry Acquisition (2018–Present)",
        "Telemetry and timing generally begin in 2018. Collection is strictly incremental and user-triggered — LatentLap never auto-downloads all seasons on startup.",
    )

    manifest = load_manifest()
    collected_sessions = manifest.get("sessions", {})
    st.write(f"**Collected raw sessions in `data/energy/raw`:** {len(collected_sessions)}")

    compatible_seasons = discover_compatible_seasons()
    with st.container(border=True):
        c_left, c_right = st.columns(2)
        with c_left:
            collect_all = st.checkbox("Select all compatible seasons (2018+)", value=False)
            selected_seasons = (
                compatible_seasons
                if collect_all
                else st.multiselect(
                    "Seasons to collect",
                    compatible_seasons,
                    default=[compatible_seasons[-2]] if len(compatible_seasons) >= 2 else compatible_seasons,
                )
            )
            selected_sessions = st.multiselect(
                "Session types",
                ["Q", "R", "SQ", "S", "FP1", "FP2", "FP3"],
                default=["Q", "R"],
            )
        with c_right:
            max_events = st.number_input("Max events per season (0 = all)", min_value=0, max_value=30, value=3)
            max_laps = st.number_input("Max clean laps per driver per session", min_value=1, max_value=10, value=1)
            include_extracts_opt = st.checkbox(
                "Include committed 2026 store/telemetry extracts when building features",
                value=True,
            )

        if st.button("Download Selected Telemetry", type="primary"):
            if not selected_seasons or not selected_sessions:
                st.warning("Choose at least one season and one session type.")
            else:
                prog_bar = st.progress(0.0, text="Starting FastF1 collection...")
                status_box = st.empty()

                def _ui_progress(done: int, total: int, msg: str) -> None:
                    prog_bar.progress(min(done / max(total, 1), 1.0), text=msg)
                    status_box.caption(msg)

                results = collect_historical_seasons(
                    seasons=[int(s) for s in selected_seasons],
                    session_types=selected_sessions,
                    max_events_per_season=None if max_events == 0 else int(max_events),
                    max_laps_per_driver=int(max_laps),
                    progress_callback=_ui_progress,
                )
                feat_df = rebuild_processed_features(
                    assumptions=assumptions,
                    include_committed_extracts=include_extracts_opt,
                )
                _load_available_lap_catalog.clear()
                st.success(
                    f"Processed {len(results)} session job(s). Feature table now has {len(feat_df)} laps."
                )

    section_header(
        "Training Pipeline",
        "Build Features & Train Random Forest + XGBoost",
        "Uses grouped train/test validation by race event or season to prevent telemetry leakage.",
    )
    with st.container(border=True):
        t1, t2, t3 = st.columns(3)
        group_choice = t1.selectbox("Validation grouping", ["event_id", "season"])
        tune_choice = t2.checkbox("Enable hyperparameter search (GroupKFold)", value=True)
        use_extracts_train = t3.checkbox("Include committed 2026 extracts", value=True, key="train_ext")

        if st.button("Rebuild Features & Train Models", type="primary"):
            with st.spinner("Building features and training Random Forest + XGBoost..."):
                try:
                    df_train_src = rebuild_processed_features(
                        assumptions=assumptions,
                        include_committed_extracts=use_extracts_train,
                    )
                    if df_train_src.empty:
                        st.error("No telemetry available to build features. Collect FastF1 data or enable committed extracts.")
                    else:
                        out = train_energy_models(
                            dataset=df_train_src,
                            group_col=group_choice,
                            tune=tune_choice,
                        )
                        _load_available_lap_catalog.clear()
                        m = out["metrics"]
                        st.success(
                            f"Training complete! Train={m['train_samples']} laps, Test={m['test_samples']} laps ({m['validation_approach']})."
                        )
                except Exception as exc:
                    st.error(f"Training failed: {exc}")
