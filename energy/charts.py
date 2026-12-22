"""energy/charts.py — Plotly interactive charts for LatentLap Energy Estimation page."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from app.plotly_theme import BASE, axis_style as _ax
from app.data_loader import TEAM_COLOURS
from energy.energy_calculator import BrakingEvent


def telemetry_speed_distance_chart(
    kin_df: pd.DataFrame,
    events: list[BrakingEvent] | None = None,
    title_prefix: str = "",
) -> go.Figure:
    """Observed Speed vs Distance with detected braking zones shaded."""
    fig = go.Figure()
    if kin_df is None or kin_df.empty:
        return fig

    fig.add_trace(
        go.Scatter(
            x=kin_df["Distance"],
            y=kin_df["Speed"],
            mode="lines",
            name="Speed (kph) [Observed]",
            line=dict(color="#26588A", width=2.2),
            hovertemplate="Dist: %{x:.0f} m<br>Speed: %{y:.1f} kph<extra></extra>",
        )
    )

    if events:
        for ev in events:
            fig.add_vrect(
                x0=ev.d_start_m,
                x1=ev.d_end_m,
                fillcolor="rgba(225, 6, 0, 0.16)",
                line_width=0,
                annotation_text=f"B{ev.event_index + 1}" if ev.event_index < 12 else None,
                annotation_position="top left",
                annotation_font=dict(size=9, color="#C8423B"),
            )

    fig.update_layout(
        **BASE,
        title=dict(text=f"{title_prefix}Speed vs Distance (with Braking Zones)", font=dict(size=14)),
        xaxis=dict(**_ax(), title="Distance (m)"),
        yaxis=dict(**_ax(), title="Speed (kph)"),
        height=340,
        hovermode="x unified",
    )
    return fig


def telemetry_throttle_distance_chart(kin_df: pd.DataFrame, title_prefix: str = "") -> go.Figure:
    """Observed Throttle (%) vs Distance."""
    fig = go.Figure()
    if kin_df is None or kin_df.empty:
        return fig

    fig.add_trace(
        go.Scatter(
            x=kin_df["Distance"],
            y=kin_df["Throttle"],
            mode="lines",
            name="Throttle (%) [Observed]",
            fill="tozeroy",
            fillcolor="rgba(116, 214, 164, 0.14)",
            line=dict(color="#138170", width=1.8),
            hovertemplate="Dist: %{x:.0f} m<br>Throttle: %{y:.1f}%<extra></extra>",
        )
    )
    fig.update_layout(
        **BASE,
        title=dict(text=f"{title_prefix}Throttle vs Distance", font=dict(size=14)),
        xaxis=dict(**_ax(), title="Distance (m)"),
        yaxis=dict(**_ax(), title="Throttle (%)", range=[0, 105]),
        height=280,
        hovermode="x unified",
    )
    return fig


def telemetry_brake_distance_chart(kin_df: pd.DataFrame, title_prefix: str = "") -> go.Figure:
    """Observed Brake signal vs Distance."""
    fig = go.Figure()
    if kin_df is None or kin_df.empty:
        return fig

    fig.add_trace(
        go.Scatter(
            x=kin_df["Distance"],
            y=kin_df["Brake"],
            mode="lines",
            name="Brake [Observed]",
            fill="tozeroy",
            fillcolor="rgba(225, 6, 0, 0.25)",
            line=dict(color="#e10600", width=1.8),
            hovertemplate="Dist: %{x:.0f} m<br>Brake: %{y:.2f}<extra></extra>",
        )
    )
    fig.update_layout(
        **BASE,
        title=dict(text=f"{title_prefix}Brake vs Distance", font=dict(size=14)),
        xaxis=dict(**_ax(), title="Distance (m)"),
        yaxis=dict(**_ax(), title="Brake (0–1)", range=[-0.05, 1.15]),
        height=280,
        hovermode="x unified",
    )
    return fig


def segment_energy_chart(segments_df: pd.DataFrame) -> go.Figure:
    """Estimated KE loss and recoverable energy proxy by track segment."""
    fig = go.Figure()
    if segments_df is None or segments_df.empty:
        return fig

    active = segments_df[segments_df["braking_ke_loss_kj"] > 0].copy()
    if active.empty:
        active = segments_df.copy()

    labels = [
        f"Seg {int(r.segment_index)} ({r.segment_type}) {int(r.d_start_m)}-{int(r.d_end_m)}m"
        for r in active.itertuples()
    ]

    fig.add_trace(
        go.Bar(
            x=labels,
            y=active["braking_ke_loss_kj"],
            name="Braking KE Loss (kJ) [Physics Estimate]",
            marker_color="#26588A",
            opacity=0.8,
        )
    )
    fig.add_trace(
        go.Bar(
            x=labels,
            y=active["estimated_recoverable_energy_kj"],
            name="Estimated Recoverable Energy (kJ) [Physics Proxy]",
            marker_color="#e10600",
            opacity=0.9,
        )
    )

    fig.update_layout(
        **BASE,
        title=dict(text="Estimated Energy by Track Segment (Physics Proxy)", font=dict(size=14)),
        xaxis=dict(**_ax(), title="Track Segment", tickangle=-28),
        yaxis=dict(**_ax(), title="Energy (kJ)"),
        barmode="group",
        height=380,
    )
    return fig


def lap_energy_comparison_chart(laps_df: pd.DataFrame) -> go.Figure:
    """Lap-by-lap estimated recoverable energy comparison across selected laps."""
    fig = go.Figure()
    if laps_df is None or laps_df.empty:
        return fig

    work = laps_df.sort_values(["driver", "lap_number"]).copy()
    for drv, grp in work.groupby("driver"):
        team = str(grp["team"].iloc[0]) if "team" in grp.columns else "Unknown"
        colour = TEAM_COLOURS.get(team, "#26588A")
        fig.add_trace(
            go.Scatter(
                x=grp["lap_number"],
                y=grp["estimated_recoverable_energy_kj"],
                mode="lines+markers",
                name=f"{drv} ({team})",
                line=dict(color=colour, width=2),
                marker=dict(size=7),
                hovertemplate=(
                    f"<b>{drv}</b> ({team})<br>"
                    "Lap %{x}<br>"
                    "Est. Recoverable: %{y:.1f} kJ<extra></extra>"
                ),
            )
        )

    fig.update_layout(
        **BASE,
        title=dict(text="Lap-by-Lap Estimated Recoverable Energy (Physics Proxy)", font=dict(size=14)),
        xaxis=dict(**_ax(), title="Lap Number"),
        yaxis=dict(**_ax(), title="Estimated Recoverable Energy (kJ)"),
        height=360,
        hovermode="x unified",
    )
    return fig


def driver_energy_comparison_chart(laps_df: pd.DataFrame) -> go.Figure:
    """Driver-level comparison of braking KE loss vs recoverable energy proxy."""
    fig = go.Figure()
    if laps_df is None or laps_df.empty:
        return fig

    agg = (
        laps_df.groupby(["driver", "team"], as_index=False)[
            ["estimated_recoverable_energy_kj", "total_braking_ke_loss_kj"]
        ]
        .mean()
        .sort_values("estimated_recoverable_energy_kj", ascending=False)
    )

    colours = [TEAM_COLOURS.get(t, "#26588A") for t in agg["team"]]
    fig.add_trace(
        go.Bar(
            x=agg["driver"],
            y=agg["estimated_recoverable_energy_kj"],
            name="Est. Recoverable (kJ)",
            marker_color=colours,
            customdata=agg["team"],
            hovertemplate="<b>%{x}</b> (%{customdata})<br>Est. Recoverable: %{y:.1f} kJ<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=agg["driver"],
            y=agg["total_braking_ke_loss_kj"],
            mode="markers",
            name="Total Braking KE Loss (kJ)",
            marker=dict(color="#1B2A41", size=8, symbol="diamond"),
            hovertemplate="<b>%{x}</b><br>Braking KE Loss: %{y:.1f} kJ<extra></extra>",
        )
    )

    fig.update_layout(
        **BASE,
        title=dict(text="Driver Energy Comparison (Mean per Lap — Physics Estimate)", font=dict(size=14)),
        xaxis=dict(**_ax(), title="Driver"),
        yaxis=dict(**_ax(), title="Energy (kJ)"),
        height=380,
    )
    return fig


def model_predictions_scatter_chart(
    eval_df: pd.DataFrame,
    model_key: str,
    model_label: str,
    colour: str = "#26588A",
) -> go.Figure:
    """Actual physics target vs ML model predicted values on held-out test split."""
    fig = go.Figure()
    pred_col = f"{model_key}_pred_kj"
    actual_col = "actual_estimated_recoverable_energy_kj"
    if eval_df is None or eval_df.empty or pred_col not in eval_df.columns:
        return fig

    y_true = eval_df[actual_col].to_numpy(dtype=float)
    y_pred = eval_df[pred_col].to_numpy(dtype=float)
    lo = float(min(np.min(y_true), np.min(y_pred))) * 0.95
    hi = float(max(np.max(y_true), np.max(y_pred))) * 1.05

    labels = [
        f"{getattr(r, 'season', '')} {getattr(r, 'circuit', '')} {getattr(r, 'driver', '')} L{getattr(r, 'lap_number', '')}"
        for r in eval_df.itertuples()
    ]

    fig.add_trace(
        go.Scatter(
            x=[lo, hi],
            y=[lo, hi],
            mode="lines",
            name="Ideal 1:1",
            line=dict(color="#138170", dash="dash", width=1.5),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=y_true,
            y=y_pred,
            mode="markers",
            name=f"{model_label} [ML Predicted]",
            marker=dict(color=colour, size=8, opacity=0.85),
            text=labels,
            hovertemplate="%{text}<br>Physics Target: %{x:.1f} kJ<br>Predicted: %{y:.1f} kJ<extra></extra>",
        )
    )

    fig.update_layout(
        **BASE,
        title=dict(text=f"{model_label} Predictions vs Physics Proxy (Held-Out Test)", font=dict(size=14)),
        xaxis=dict(**_ax(), title="Physics Proxy Target (kJ)"),
        yaxis=dict(**_ax(), title=f"{model_label} Predicted (kJ)"),
        height=370,
    )
    return fig


def model_performance_comparison_chart(metrics: dict[str, Any]) -> go.Figure:
    """Compare MAE, RMSE, and R² across Random Forest, XGBoost, and Physics Baseline."""
    fig = go.Figure()
    if not metrics:
        return fig

    entries = []
    for key, label in (("random_forest", "Random Forest"), ("xgboost", "XGBoost")):
        m = metrics.get("models", {}).get(key)
        if m:
            entries.append((label, m["mae"], m["rmse"], m["r2"]))
    for key, label in (("physics_baseline", "Macro Physics Baseline"), ("mean_baseline", "Mean Baseline")):
        m = metrics.get("baselines", {}).get(key)
        if m:
            entries.append((label, m["mae"], m["rmse"], m["r2"]))

    if not entries:
        return fig

    names = [e[0] for e in entries]
    maes = [e[1] for e in entries]
    rmses = [e[2] for e in entries]

    fig.add_trace(go.Bar(x=names, y=maes, name="MAE (kJ)", marker_color="#26588A"))
    fig.add_trace(go.Bar(x=names, y=rmses, name="RMSE (kJ)", marker_color="#e10600"))

    fig.update_layout(
        **BASE,
        title=dict(text="Model & Baseline Error Comparison (Lower is Better)", font=dict(size=14)),
        xaxis=dict(**_ax(), title="Model / Baseline"),
        yaxis=dict(**_ax(), title="Error (kJ)"),
        barmode="group",
        height=360,
    )
    return fig


def feature_importance_chart(importances: list[dict[str, Any]], model_label: str, colour: str = "#26588A") -> go.Figure:
    """Horizontal bar chart of top ML feature importances."""
    fig = go.Figure()
    if not importances:
        return fig

    df = pd.DataFrame(importances).head(12).iloc[::-1]
    fig.add_trace(
        go.Bar(
            x=df["importance"],
            y=df["feature"],
            orientation="h",
            marker_color=colour,
            name=model_label,
            hovertemplate="%{y}: %{x:.4f}<extra></extra>",
        )
    )
    fig.update_layout(
        **BASE,
        title=dict(text=f"{model_label} — Top Feature Importances", font=dict(size=14)),
        xaxis=dict(**_ax(), title="Relative Importance"),
        yaxis=dict(**_ax(), title=""),
        height=380,
    )
    return fig


def error_distribution_chart(eval_df: pd.DataFrame) -> go.Figure:
    """Prediction residual distribution (Predicted - Physics Proxy) for RF and XGBoost."""
    fig = go.Figure()
    if eval_df is None or eval_df.empty:
        return fig

    if "random_forest_error_kj" in eval_df.columns:
        fig.add_trace(
            go.Histogram(
                x=eval_df["random_forest_error_kj"],
                name="Random Forest Error (kJ)",
                marker_color="#26588A",
                opacity=0.65,
                nbinsx=25,
            )
        )
    if "xgboost_error_kj" in eval_df.columns:
        fig.add_trace(
            go.Histogram(
                x=eval_df["xgboost_error_kj"],
                name="XGBoost Error (kJ)",
                marker_color="#e10600",
                opacity=0.65,
                nbinsx=25,
            )
        )

    fig.add_vline(x=0.0, line_dash="dash", line_color="#138170")
    fig.update_layout(
        **BASE,
        title=dict(text="Prediction Error Distribution (Predicted − Physics Target)", font=dict(size=14)),
        xaxis=dict(**_ax(), title="Residual Error (kJ)"),
        yaxis=dict(**_ax(), title="Count"),
        barmode="overlay",
        height=350,
    )
    return fig
