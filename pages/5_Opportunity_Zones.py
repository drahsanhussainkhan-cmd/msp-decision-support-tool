"""
Opportunity Zones for New Water Uses
=====================================
Interactive map showing grid cells suitable for five new marine use
categories: Offshore Wind (Fixed), Offshore Wind (Floating), Aquaculture,
Tourism, and Conservation.

Users can toggle each use type on/off via checkboxes. The map displays
suitable cells with distinct colours per use type. A summary table shows
cell count, estimated area, mean depth, and mean conflict potential.
"""

import sqlite3
from pathlib import Path

import pandas as pd
import streamlit as st
import pydeck as pdk
import altair as alt

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
DB_PATH = Path(__file__).resolve().parent.parent / "database" / "msp_tool.db"

CELL_AREA_KM2 = 25  # each grid cell represents approximately 25 km2

USE_TYPES = {
    "wind_fixed_suitable": {
        "label": "Offshore Wind (Fixed)",
        "color": [31, 119, 180, 200],     # blue
        "hex": "#1f77b4",
    },
    "wind_floating_suitable": {
        "label": "Offshore Wind (Floating)",
        "color": [148, 103, 189, 200],    # purple
        "hex": "#9467bd",
    },
    "aquaculture_suitable": {
        "label": "Aquaculture",
        "color": [44, 160, 44, 200],      # green
        "hex": "#2ca02c",
    },
    "tourism_suitable": {
        "label": "Tourism",
        "color": [255, 127, 14, 200],     # orange
        "hex": "#ff7f0e",
    },
    "conservation_suitable": {
        "label": "Conservation",
        "color": [214, 39, 40, 200],      # red
        "hex": "#d62728",
    },
}


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------
@st.cache_data(ttl=300)
def load_grid_cells() -> pd.DataFrame:
    """Load grid cells with coordinates, suitability flags, depth, and conflict."""
    conn = sqlite3.connect(str(DB_PATH))
    cols = [
        "cell_id", "centroid_lon", "centroid_lat",
        "depth_mean", "conflict_potential",
        "wind_fixed_suitable", "wind_floating_suitable",
        "aquaculture_suitable", "tourism_suitable",
        "conservation_suitable", "any_new_use", "n_suitable_uses",
    ]
    df = pd.read_sql_query(f"SELECT {', '.join(cols)} FROM grid_cells", conn)
    conn.close()
    return df


# ---------------------------------------------------------------------------
# Page setup
# ---------------------------------------------------------------------------
try:
    st.set_page_config(
        page_title="Opportunity Zones for New Water Uses",
        page_icon=":bulb:",
        layout="wide",
    )
except st.errors.StreamlitAPIException:
    pass

st.title("Opportunity Zones for New Water Uses")
st.markdown(
    "Identify grid cells suitable for five potential marine uses based on "
    "bathymetric, environmental, and regulatory screening criteria. "
    "Toggle each use type to explore spatial suitability patterns."
)

st.divider()

# ---------------------------------------------------------------------------
# Load data
# ---------------------------------------------------------------------------
df = load_grid_cells()

if df.empty:
    st.warning(
        "No grid cell data found in the database. "
        "Please run the database initialisation script first."
    )
    st.stop()

# ---------------------------------------------------------------------------
# Use type toggles (checkboxes)
# ---------------------------------------------------------------------------
st.subheader("Select Use Types to Display")

toggle_cols = st.columns(len(USE_TYPES))
active_uses = {}
for i, (col_name, info) in enumerate(USE_TYPES.items()):
    with toggle_cols[i]:
        hex_color = info["hex"]
        st.markdown(
            f'<span style="color:{hex_color};font-size:18px;">&#9632;</span> '
            f'**{info["label"]}**',
            unsafe_allow_html=True,
        )
        active_uses[col_name] = st.checkbox(
            f"Show {info['label']}",
            value=True,
            key=f"toggle_{col_name}",
            label_visibility="collapsed",
        )

st.divider()

# ---------------------------------------------------------------------------
# Summary metrics
# ---------------------------------------------------------------------------
total_suitable = int(df["any_new_use"].sum())
total_cells = len(df)
pct_suitable = total_suitable / total_cells * 100 if total_cells > 0 else 0

mcol1, mcol2, mcol3, mcol4 = st.columns(4)
mcol1.metric("Total Grid Cells", f"{total_cells:,}")
mcol2.metric("Cells with Any Suitability", f"{total_suitable:,}")
mcol3.metric("Suitability Coverage", f"{pct_suitable:.1f}%")
mcol4.metric(
    "Estimated Suitable Area",
    f"{total_suitable * CELL_AREA_KM2:,} km2",
)

st.divider()

# ---------------------------------------------------------------------------
# Pydeck map
# ---------------------------------------------------------------------------
st.subheader("Opportunity Zone Map")

layers = []
legend_items = []

for col_name, info in USE_TYPES.items():
    if not active_uses.get(col_name, False):
        continue

    suitable_df = df[df[col_name] == 1][
        ["centroid_lon", "centroid_lat", "cell_id", "depth_mean", "conflict_potential"]
    ].copy()
    suitable_df["color"] = [info["color"]] * len(suitable_df)
    suitable_df["use_type"] = info["label"]
    suitable_df["depth_display"] = suitable_df["depth_mean"].round(1)
    suitable_df["conflict_display"] = suitable_df["conflict_potential"].round(4)

    layer = pdk.Layer(
        "ScatterplotLayer",
        data=suitable_df,
        get_position=["centroid_lon", "centroid_lat"],
        get_fill_color="color",
        get_radius=2500,
        pickable=True,
        opacity=0.8,
        radius_min_pixels=2,
        radius_max_pixels=8,
    )
    layers.append(layer)
    legend_items.append((info["label"], info["hex"], len(suitable_df)))

if not layers:
    st.info("No use types selected. Enable at least one checkbox above to view the map.")
else:
    view_state = pdk.ViewState(
        latitude=39.5,
        longitude=33,
        zoom=5,
        pitch=0,
    )

    tooltip = {
        "html": (
            "<b>Cell:</b> {cell_id}<br/>"
            "<b>Use Type:</b> {use_type}<br/>"
            "<b>Depth:</b> {depth_display} m<br/>"
            "<b>Conflict Potential:</b> {conflict_display}"
        ),
        "style": {"backgroundColor": "#2b2b2b", "color": "white", "fontSize": "12px"},
    }

    deck = pdk.Deck(
        layers=layers,
        initial_view_state=view_state,
        tooltip=tooltip,
        map_style="light",
    )

    st.pydeck_chart(deck, use_container_width=True)

    # Map legend
    leg_cols = st.columns(len(legend_items))
    for i, (label, hex_color, count) in enumerate(legend_items):
        leg_cols[i].markdown(
            f'<span style="color:{hex_color};font-size:20px;">&#9632;</span> '
            f'**{label}** ({count:,} cells)',
            unsafe_allow_html=True,
        )

st.divider()

# ---------------------------------------------------------------------------
# Summary table
# ---------------------------------------------------------------------------
st.subheader("Suitability Summary by Use Type")

summary_rows = []
for col_name, info in USE_TYPES.items():
    suitable_cells = df[df[col_name] == 1]
    n_cells = len(suitable_cells)
    area_km2 = n_cells * CELL_AREA_KM2
    mean_depth = suitable_cells["depth_mean"].mean() if n_cells > 0 else 0
    mean_conflict = suitable_cells["conflict_potential"].mean() if n_cells > 0 else 0

    summary_rows.append({
        "Use Type": info["label"],
        "Suitable Cells": n_cells,
        "Estimated Area (km2)": area_km2,
        "Mean Depth (m)": round(mean_depth, 1),
        "Mean Conflict Potential": round(mean_conflict, 4),
    })

summary_df = pd.DataFrame(summary_rows)
st.dataframe(summary_df, use_container_width=True, hide_index=True)

st.divider()

# ---------------------------------------------------------------------------
# Bar chart -- suitable cells per use type
# ---------------------------------------------------------------------------
st.subheader("Suitable Cells by Use Type")

bar_df = summary_df[["Use Type", "Suitable Cells"]].copy()

bar_chart = (
    alt.Chart(bar_df)
    .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
    .encode(
        x=alt.X("Suitable Cells:Q", title="Number of Suitable Cells"),
        y=alt.Y("Use Type:N", sort="-x", title="Use Type"),
        color=alt.Color(
            "Use Type:N",
            scale=alt.Scale(
                domain=[info["label"] for info in USE_TYPES.values()],
                range=[info["hex"] for info in USE_TYPES.values()],
            ),
            legend=None,
        ),
        tooltip=[
            alt.Tooltip("Use Type:N"),
            alt.Tooltip("Suitable Cells:Q", title="Count"),
        ],
    )
    .properties(height=250)
)

st.altair_chart(bar_chart, use_container_width=True)

st.divider()

# ---------------------------------------------------------------------------
# Multi-use overlap analysis
# ---------------------------------------------------------------------------
st.subheader("Multi-Use Suitability Overlap")
st.markdown(
    "How many cells are suitable for multiple uses simultaneously? "
    "Cells with higher overlap may present co-location opportunities "
    "or require careful spatial planning."
)

overlap_counts = df["n_suitable_uses"].value_counts().sort_index()
overlap_df = pd.DataFrame({
    "Number of Suitable Uses": overlap_counts.index,
    "Cell Count": overlap_counts.values,
})
# Only show rows where at least 1 use
overlap_df = overlap_df[overlap_df["Number of Suitable Uses"] > 0]

if not overlap_df.empty:
    overlap_chart = (
        alt.Chart(overlap_df)
        .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, color="#636efa")
        .encode(
            x=alt.X("Number of Suitable Uses:O", title="Number of Suitable Uses"),
            y=alt.Y("Cell Count:Q", title="Number of Cells"),
            tooltip=[
                alt.Tooltip("Number of Suitable Uses:O"),
                alt.Tooltip("Cell Count:Q"),
            ],
        )
        .properties(height=250)
    )
    st.altair_chart(overlap_chart, use_container_width=True)
else:
    st.info("No cells are suitable for any new use in the current dataset.")

# ---------------------------------------------------------------------------
# Footer
# ---------------------------------------------------------------------------
st.divider()
st.caption(
    f"Data source: msp_tool.db | "
    f"Total grid cells: {total_cells:,} | "
    f"Cells with suitability: {total_suitable:,} | "
    f"Cell area: {CELL_AREA_KM2} km2"
)
