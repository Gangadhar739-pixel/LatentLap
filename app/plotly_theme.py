"""Presentation defaults for charts, including figures with explicit layouts."""

import plotly.graph_objects as go
import streamlit as st

SERIES = ["#1F3A5F", "#D4202A", "#147B72", "#B36B00", "#63789A", "#6C4AB6"]
FONT = dict(color="#1B2A41", family="Inter, Arial, sans-serif", size=13)
GRID = "#E8ECF3"
SURFACE = "#FFFFFF"
BASE = dict(
    paper_bgcolor=SURFACE,
    plot_bgcolor=SURFACE,
    font=FONT,
    legend=dict(bgcolor=SURFACE, orientation="h", y=1.02, yanchor="bottom", x=0),
    margin=dict(l=55, r=35, t=85, b=55),
)


def axis_style() -> dict:
    return dict(gridcolor=GRID, zerolinecolor="#A9B6CA", linecolor="#C5CEDC")


def chart(fig: go.Figure, **options):
    """Style the rendered chart without modifying the underlying observations."""
    fig.update_layout(
        paper_bgcolor=SURFACE,
        plot_bgcolor=SURFACE,
        font=FONT,
        title_font=dict(size=16),
        title_x=0.02,
        hoverlabel=dict(bgcolor=SURFACE, font=FONT),
    )
    fig.update_xaxes(**axis_style())
    fig.update_yaxes(**axis_style())
    return st.plotly_chart(fig, theme=None, **options)
