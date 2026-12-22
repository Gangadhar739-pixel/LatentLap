"""LatentLap entry point. Keep the original public URLs stable."""

import streamlit as st

st.set_page_config(layout="wide", initial_sidebar_state="auto")
st.logo(
    """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 208 40">
<path fill="#ef3545" d="M10 6h10L10 30H0zM24 6h5L19 30h-5z"/>
<text x="36" y="27" fill="#fff" style="font:italic 800 24px Arial,sans-serif;letter-spacing:1px">LATENTLAP</text>
</svg>""",
    size="large",
    icon_image="""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 36 36">
<path fill="#d4202a" d="M11 6h10L11 30H1zM25 6h6L21 30h-6z"/></svg>""",
)


def page(file: str, title: str, icon: str) -> st.Page:
    return st.Page(
        f"pages/{file}.py",
        title=title,
        icon=f":material/{icon}:",
        url_path=file.split("_", 1)[1],
    )


selected = st.navigation(
    {
        "Overview": [
            st.Page(
                "app/overview.py", title="Home", icon=":material/home:", default=True
            ),
            page("8_Lap_Efficiency", "Lap Efficiency", "speed"),
        ],
        "Race analysis": [
            page("2_Race_Analysis", "Race Analysis", "flag"),
            page("3_Teams_and_Drivers", "Teams and Drivers", "groups"),
            page("4_Upgrades_and_News", "Upgrades and News", "build"),
        ],
        "Models & insights": [
            page("1_Predictions", "Predictions", "query_stats"),
            page("5_ERS_Explorer", "ERS Explorer", "bolt"),
            page("7_Energy_Estimation", "Energy Estimation", "battery_charging_full"),
            page("6_Ask_the_Engineer", "Ask the Engineer", "forum"),
        ],
    },
    expanded=True,
)
selected.run()
st.sidebar.caption("VVCE  ·  CSE (AI & ML)  /  Mini-project")
