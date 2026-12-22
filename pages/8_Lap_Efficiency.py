"""Monza lap comparison and pilot validation. Reads local results only."""

import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.plotly_theme import SERIES, chart as render_chart
from app.ui import inject_global_css, page_header
from energy.lap_work import FEATURES, KEY, OUT

st.set_page_config(page_title="Lap efficiency · LatentLap", layout="wide")
inject_global_css()


def read(name: str) -> pd.DataFrame:
    return pd.read_csv(OUT / f"{name}.csv")


cfg = yaml.safe_load((OUT / "settings.yaml").read_text())
laps = read("laps_energy").merge(read("features"), on=KEY, validate="1:1")
sections = read("sections")
year0, car0 = cfg["pilot"]
page_header(
    f"{cfg['circuit']}  /  {len(laps)} clean laps  /  OpenF1 × FastF1",
    "Lap energy efficiency",
    "How much positive mechanical work does a lap require at a similar pace? Estimates use fixed vehicle assumptions. Fuel use and battery discharge remain unknown.",
)
compare, drivers, models = st.tabs(
    ["Lap comparison", "Drivers & seasons", "ML validation & SHAP"]
)
with compare:
    with st.container(key="lap_filters"):
        a, b, c, d = st.columns(4)
    year = a.selectbox("Race year", list(cfg["sessions"]))
    driver = b.selectbox("Car number", cfg["drivers"])
    race = laps[(laps.year == year) & (laps.driver == driver)].set_index("lap")
    nums = race.index.tolist()
    ref = c.selectbox("Reference lap", nums, index=nums.index(49) if 49 in nums else 0)
    choices = [i for i in nums if i != ref]
    other = d.selectbox(
        "Comparison lap", choices, index=choices.index(50) if 50 in choices else 0
    )
    first, second = race.loc[ref], race.loc[other]
    st.caption(
        f"L{ref} · {first.compound} · stint {first.stint}   →   L{other} · {second.compound} · stint {second.stint}     |     All changes are comparison minus reference."
    )
    sub = sections[(sections.year == year) & (sections.driver == driver)]

    def windows(n: int) -> pd.DataFrame:
        return sub[sub.lap == n].set_index("section")[["seconds", "work_mj"]]

    delta = windows(other) - windows(ref)
    zone = st.selectbox("Circuit section", list(cfg["sections"]))
    lo, hi = cfg["sections"][zone]
    st.caption(
        f"{zone} · {lo:,}–{hi:,} m from the start line. Each card shows the comparison value and its change."
    )
    with st.container(key="lap_metrics"):
        cards = st.columns(4)
    for col, label, v, u, unit in zip(
        cards,
        ["Lap time", "Lap work", "Section time", "Section work"],
        [second.lap_s, second.work_mj, *windows(other).loc[zone]],
        [first.lap_s, first.work_mj, *windows(ref).loc[zone]],
        ["s", "MJ", "s", "MJ"],
    ):
        col.metric(
            label, f"{v:.3f} {unit}", f"{v - u:+.3f} {unit}", delta_color="inverse"
        )
    if (second.work_mj - first.work_mj) * delta.loc[zone, "work_mj"] < 0:
        st.info(
            f"The work difference reverses in {zone}. The rest of the lap accounts for {second.work_mj - first.work_mj - delta.loc[zone, 'work_mj']:+.3f} MJ."
        )
    left, right = st.columns([3, 2])
    with left:
        st.markdown("**Work difference by section**")
        st.caption("Left of zero uses less work. Right of zero uses more.")
        fig = px.bar(
            delta.reset_index(),
            x="work_mj",
            y="section",
            orientation="h",
            color=delta.work_mj > 0,
            color_discrete_map={True: "#C8423B", False: "#138170"},
            labels={"work_mj": "Change in work (MJ)", "section": ""},
            hover_data={"seconds":":+.3f","work_mj":":+.3f"},
        )
        fig.update_layout(showlegend=False, height=300, margin={"t": 10, "b": 15})
        render_chart(fig, use_container_width=True)
    with right:
        st.markdown("**Where did extra work buy little time?**")
        limit = st.number_input("Small time gain (s)", 0.0, 1.0, 0.05, 0.01)
        delta["Review"] = (delta.work_mj > 0) & (delta.seconds >= -limit)
        st.dataframe(
            delta.rename(columns={"seconds": "Δ s", "work_mj": "Δ MJ"}).round(3)
        )
        st.caption(
            "Review marks extra work with a small gain or a time loss. Windows cover only parts of the lap."
        )
    st.subheader("Find lower-work laps at similar pace")
    tol = st.slider(
        "Allowed time difference (s)", 0.0, 1.0, float(cfg["pace_tolerance_s"]), 0.01
    )
    matches = race[
        (race.stint == first.stint)
        & ((race.lap_s - first.lap_s).abs() <= tol)
        & (race.work_mj < first.work_mj)
    ].sort_values("work_mj")
    if matches.empty:
        st.caption("No lower-work lap within this tolerance and stint.")
    else:
        best = matches.iloc[0]
        st.success(
            f"Lap {best.name} required {first.work_mj - best.work_mj:.3f} MJ less than lap {ref} at {best.lap_s - first.lap_s:+.3f} s in the same stint."
        )
        st.dataframe(
            matches[
                [
                    "lap_s",
                    "work_mj",
                    "brake_m",
                    "minimum_kph",
                    "throttle_change",
                    "full_share",
                ]
            ].round(3)
        )
    with st.expander("Inspect both laps and driving features"):
        st.dataframe(race.loc[[ref, other]].T.astype(str))
        st.caption(
            "Braking position in metres, minimum speed in km/h, mean absolute throttle change in percentage points and full-throttle distance fraction."
        )
    with st.expander("Would the result change with a different drag assumption?"):
        pct = cfg["drag_variation"]
        cols = ["low_drag_mj", "work_mj", "high_drag_mj"]
        scenarios = race.loc[[ref, other], cols].T
        scenarios.index = [f"Drag area −{pct:.0%}", "Original", f"Drag area +{pct:.0%}"]
        scenarios["Δ MJ"] = scenarios[other] - scenarios[ref]
        scenarios.columns = [f"L{ref} (MJ)", f"L{other} (MJ)", "Δ MJ"]
        st.dataframe(scenarios.round(3))
        st.caption(
            "Both laps use the same drag area in each row. All other inputs stay fixed."
        )
    trace_path = OUT / "telemetry_clean.parquet"
    if trace_path.exists():
        trace = pd.read_parquet(
            trace_path,
            filters=[
                ("year", "=", year),
                ("driver", "=", driver),
                ("lap", "in", [ref, other]),
            ],
        )
        trace["Lap"] = trace.lap.astype(str)
        channel = st.radio(
            "Distance trace", ["speed", "throttle", "cumulative_mj"], horizontal=True
        )
        fig = px.line(
            color_discrete_sequence=SERIES,
            data_frame=trace,
            x="distance_m",
            y=channel,
            color="Lap",
            labels={
                "distance_m": "Distance (m)",
                "speed": "Speed (km/h)",
                "throttle": "Throttle (%)",
                "cumulative_mj": "Cumulative work (MJ)",
            },
        )
        fig.add_vrect(x0=lo, x1=hi, fillcolor="#C8423B", opacity=0.12, line_width=0)
        render_chart(fig, use_container_width=True)

with drivers:
    st.subheader("Same circuit, different race conditions")
    st.caption(
        "Compare trends only. Tyres, traffic, fuel load and setup can change between laps and seasons."
    )
    overview = laps.groupby(["year", "driver"]).agg(
        laps=("lap", "size"),
        mean_s=("lap_s", "mean"),
        mean_MJ=("work_mj", "mean"),
        mean_score=("score", "mean"),
    )
    st.dataframe(overview.round(3), use_container_width=True)
    metric = st.radio("Vertical axis", ["work_mj", "score", "lap_s"], horizontal=True)
    fig = px.scatter(
        color_discrete_sequence=SERIES,
        data_frame=laps.assign(Car=laps.driver.astype(str)),
        x="lap",
        y=metric,
        color="Car",
        facet_col="year",
        hover_data=["compound", "stint", "lap_s", "work_mj"],
        labels={
            "lap": "Lap",
            "work_mj": "Work (MJ)",
            "score": "Experimental score",
            "lap_s": "Time (s)",
        },
    )
    render_chart(fig, use_container_width=True)
    st.caption(
        f"Experimental score = work × (lap time / car’s best clean time in that race)^{cfg['time_weight']}. Lower is better for this weighting. There is no validated exchange rate between seconds and MJ."
    )
    st.download_button(
        "Download lap summaries", laps.to_csv(index=False), "monza_laps.csv", "text/csv"
    )

with models:
    st.subheader(f"Chronological test · {year0} · car {car0}")
    labels = {
        "work_mj": "Work (MJ)",
        "lap_s": "Lap time (s)",
        "score": "Experimental score",
    }
    target = st.radio(
        "Prediction target", list(labels), format_func=labels.get, horizontal=True
    )
    metrics = read("metrics").query("target == @target").drop(columns="target")
    pred = read("predictions").query("target == @target")
    impacts = read("shap").query("target == @target").set_index("lap")
    winner = impacts.model.iloc[0]
    st.caption(
        f"{cfg['validation_folds']} expanding validation folds select {winner} by MAE. The final {len(impacts)} laps are held out. Score models use only training laps for the best time."
    )
    st.dataframe(metrics.set_index("model").round(3), use_container_width=True)
    if metrics.r2.max() < 0:
        st.warning(
            "Every test R² is negative. These models missed much of the variation between later laps. Use the direct calculation for lap comparisons."
        )
    curves = pred.pivot(index="lap", columns="model", values="prediction")
    curves["Observed target"] = pred.groupby("lap").actual.first()
    st.line_chart(curves)
    test = impacts.index.tolist()
    lap = st.selectbox(
        "Explain test lap", test, index=test.index(50) if 50 in test else 0
    )
    row = pred[(pred.model == winner) & (pred.lap == lap)].iloc[0]
    for col, label, value in zip(
        st.columns(3),
        ["Target", "Prediction", "Signed error"],
        [row.actual, row.prediction, row.error],
    ):
        col.metric(label, f"{value:.3f}")
    st.markdown(
        f"**{winner} · SHAP contributions**  ·  starting value {impacts.loc[lap, 'base']:.3f}"
    )
    values = laps[
        (laps.driver == car0) & (laps.year == year0) & (laps.lap == lap)
    ].iloc[0]
    chart = pd.DataFrame(
        {
            "Feature": [
                "Braking point (m)",
                "Minimum speed (km/h)",
                "Throttle variation (pp)",
                "Full-throttle share",
            ],
            "Input": values[FEATURES].astype(float).values,
            "Contribution": impacts.loc[lap, FEATURES].astype(float).values,
            "Mean absolute SHAP": impacts[FEATURES].abs().mean().values,
        }
    )
    render_chart(
        px.bar(
            chart,
            x="Contribution",
            y="Feature",
            orientation="h",
            hover_data=["Input"],
            labels={"Contribution": labels[target]},
        ),
        use_container_width=True,
    )
    st.dataframe(chart.round(4), hide_index=True)
    st.caption(
        "Contributions explain the fitted model. They cannot establish what would happen if the driver changed a single input."
    )

with st.expander("Physics, data sources and exclusions"):
    st.write(
        "Each interval adds kinetic energy change, drag work and rolling resistance. Negative totals contribute zero. The 2026 regulations motivate the question. Historical laps cannot establish 2026 power-unit efficiency."
    )
    st.json(cfg)
    st.dataframe(read("excluded"), hide_index=True)
