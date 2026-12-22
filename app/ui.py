"""Common LatentLap presentation components."""
import html
from pathlib import Path
from typing import Iterable, Sequence

import streamlit as st


def inject_global_css() -> None:
    """Load a single stylesheet, shared by every dashboard route."""
    st.html(Path(__file__).with_name("theme.css"))


def page_header(eyebrow: str, title: str, body: str = "") -> None:
    body_html = f"<p>{html.escape(body)}</p>" if body else ""
    st.markdown(
        f"""
<div class="ll-page-head">
    <div class="eyebrow">{html.escape(eyebrow)}</div>
    <h1>{html.escape(title)}</h1>
    {body_html}
</div>
        """,
        unsafe_allow_html=True,
    )


def section_header(eyebrow: str, title: str, body: str = "") -> None:
    body_html = f"<p>{html.escape(body)}</p>" if body else ""
    st.markdown(
        f"""
<div class="ll-section-head">
    <div class="eyebrow">{html.escape(eyebrow)}</div>
    <h2>{html.escape(title)}</h2>
    {body_html}
</div>
        """,
        unsafe_allow_html=True,
    )


def _cta_html(label: str, href: str, style: str = "primary") -> str:
    css_class = "ll-cta-primary" if style == "primary" else "ll-cta-secondary"
    return (
        f'<a class="ll-cta {css_class}" href="{html.escape(href, quote=True)}" '
        f'target="_blank" rel="noopener noreferrer">{html.escape(label)}</a>'
    )


def intent_grid(
    cards: Sequence[
        tuple[str, str, str, Sequence[tuple[str, str, str]]]
    ]
) -> None:
    """Render equal-height intent cards with their actions inside each card."""
    rendered = []
    for number, title, body, actions in cards:
        action_html = "".join(_cta_html(label, href, style) for label, href, style in actions)
        rendered.append(
            f"""
<div class="ll-intent-card">
    <div class="ll-intent-copy">
        <div class="ll-intent-no">{html.escape(number)}</div>
        <h3>{html.escape(title)}</h3>
        <p>{html.escape(body)}</p>
    </div>
    <div class="ll-intent-actions">{action_html}</div>
</div>
            """
        )

    st.markdown(
        '<div class="ll-intent-grid">' + "".join(rendered) + "</div>",
        unsafe_allow_html=True,
    )


def methodology_strip(steps: Iterable[tuple[str, str]]) -> None:
    blocks = []
    for idx, (title, body) in enumerate(steps, start=1):
        cls = "ll-method-step active" if idx == 1 else "ll-method-step"
        blocks.append(
            f"""
<div class="{cls}">
    <div class="num">0{idx}</div>
    <strong>{html.escape(title)}</strong>
    <span>{html.escape(body)}</span>
</div>
            """
        )
    st.markdown(
        '<div class="ll-method-grid">' + "".join(blocks) + "</div>",
        unsafe_allow_html=True,
    )
