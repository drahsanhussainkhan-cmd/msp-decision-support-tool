"""
Coastal Complexity Analysis
============================
Interactive map and statistics for the 6 coastal complexity indices
computed across 13,583 grid cells covering Turkish coastal waters.

Provides:
- Dropdown to select which index to visualise
- Pydeck ScatterplotLayer map with blue-to-red colour gradient
- Histogram of the selected index distribution
- DBSCAN cluster summary table with per-cluster mean of each index
"""

import sqlite3
from pathlib import Path

import pandas as pd
import numpy as np
import streamlit as st
import pydeck as pdk
import altair as alt

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
DB_PATH = Path(__file__).resolve().parent.parent / "database" / "msp_tool.db"

INDEX_COLUMNS = {
    "use_intensity": "Use Intensity",
    "conflict_potential": "Conflict Potential",
    "ecological_sensitivity": "Ecological Sensitivity",
    "socioeconomic_pressure": "Socioeconomic Pressure",
    "legal_constraint": "Legal Constraint",
    "overall_complexity": "Overall Complexity",
}

CLUSTER_LABELS = {
    -1: "Noise / Outlier",
    0: "Low Complexity",
    1: "High Complexity",
    2: "Moderate Complexity",
}


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------
@st.cache_data(ttl=300)
def load_grid_cells() -> pd.DataFrame:
    """Load all grid cells with coordinates, indices, and cluster assignment."""
    conn = sqlite3.connect(str(DB_PATH))
    cols = ", ".join(
        ["cell_id", "centroid_lon", "centroid_lat", "cluster_dbscan"]
        + list(INDEX_COLUMNS.keys())
    )
    df = pd.read_sql_query(f"SELECT {cols} FROM grid_cells", conn)
    conn.close()
    return df


def value_to_color(value: float, vmin: float, vmax: float) -> list:
    """Map a normalised value to a blue-to-red RGBA colour.

    Blue (low) -> White (mid) -> Red (high).
    """
    if vmax == vmin:
        return [200, 200, 200, 180]
    t = (value - vmin) / (vmax - vmin)
    t = max(0.0, min(1.0, t))
    if t < 0.5:
        # Blue to white
        ratio = t / 0.5
        r = int(49 + ratio * (255 - 49))
        g = int(54 + ratio * (255 - 54))
        b = int(149 + ratio * (255 - 149))
    else:
        # White to red
        ratio = (t - 0.5) / 0.5
        r = 255
        g = int(255 - ratio * (255 - 30))
        b = int(255 - ratio * (255 - 30))
    return [r, g, b, 190]


# ---------------------------------------------------------------------------
# Page setup
# ---------------------------------------------------------------------------
try:
    st.set_page_config(
        page_title="Coastal Complexity Analysis",
        page_icon=":world_map:",
        layout="wide",
    )
except st.errors.StreamlitAPIException:
    pass

st.title("Coastal Complexity Analysis")
st.markdown(
    "Explore the six coastal complexity indices computed for every grid cell "
    "in the Turkish coastal study area. Select an index below to visualise "
    "its spatial distribution and statistical summary."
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
# Index selector
# ---------------------------------------------------------------------------
selected_index = st.selectbox(
    "Select complexity index to visualise",
    options=list(INDEX_COLUMNS.keys()),
    format_func=lambda k: INDEX_COLUMNS[k],
    index=5,  # default to overall_complexity
    help="Choose one of the six composite indices to map and analyse.",
)

selected_label = INDEX_COLUMNS[selected_index]

st.divider()

# ---------------------------------------------------------------------------
# Summary metrics
# ---------------------------------------------------------------------------
col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("Grid Cells", f"{len(df):,}")
col2.metric("Mean", f"{df[selected_index].mean():.4f}")
col3.metric("Median", f"{df[selected_index].median():.4f}")
col4.metric("Std Dev", f"{df[selected_index].std():.4f}")
col5.metric("Range", f"{df[selected_index].min():.3f} -- {df[selected_index].max():.3f}")

st.divider()

# ---------------------------------------------------------------------------
# Pydeck map
# ---------------------------------------------------------------------------
st.subheader(f"Spatial Distribution: {selected_label}")

vmin = float(df[selected_index].min())
vmax = float(df[selected_index].max())

# Compute colours
map_df = df[["centroid_lon", "centroid_lat", selected_index, "cell_id", "cluster_dbscan"]].copy()
map_df["color"] = map_df[selected_index].apply(lambda v: value_to_color(v, vmin, vmax))
map_df["cluster_label"] = map_df["cluster_dbscan"].map(CLUSTER_LABELS).fillna("Unknown")
map_df["value_display"] = map_df[selected_index].round(4)

view_state = pdk.ViewState(
    latitude=39.5,
    longitude=33,
    zoom=5,
    pitch=0,
)

scatter_layer = pdk.Layer(
    "ScatterplotLayer",
    data=map_df,
    get_position=["centroid_lon", "centroid_lat"],
    get_fill_color="color",
    get_radius=2500,
    pickable=True,
    opacity=0.8,
    radius_min_pixels=1,
    radius_max_pixels=6,
)

tooltip = {
    "html": (
        "<b>Cell:</b> {cell_id}<br/>"
        f"<b>{selected_label}:</b> {{value_display}}<br/>"
        "<b>Cluster:</b> {cluster_label}<br/>"
        "<b>Lon:</b> {centroid_lon}<br/>"
        "<b>Lat:</b> {centroid_lat}"
    ),
    "style": {"backgroundColor": "#2b2b2b", "color": "white", "fontSize": "12px"},
}

deck = pdk.Deck(
    layers=[scatter_layer],
    initial_view_state=view_state,
    tooltip=tooltip,
    map_style="light",
)

st.pydeck_chart(deck, use_container_width=True)

# Colour legend
legend_cols = st.columns(5)
gradient_labels = ["Low", "", "Medium", "", "High"]
gradient_colors = ["#313696", "#74add1", "#ffffff", "#f46d43", "#a50026"]
for i, (lbl, clr) in enumerate(zip(gradient_labels, gradient_colors)):
    border = "1px solid #ccc" if clr == "#ffffff" else "none"
    legend_cols[i].markdown(
        f'<div style="text-align:center;">'
        f'<span style="display:inline-block;width:40px;height:14px;'
        f'background:{clr};border:{border};border-radius:2px;"></span>'
        f'<br/><span style="font-size:0.75em;">{lbl}</span></div>',
        unsafe_allow_html=True,
    )

st.divider()

# ---------------------------------------------------------------------------
# Histogram
# ---------------------------------------------------------------------------
st.subheader(f"Distribution: {selected_label}")

hist_df = df[[selected_index]].copy()
hist_df.columns = ["value"]

histogram = (
    alt.Chart(hist_df)
    .mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
    .encode(
        x=alt.X(
            "value:Q",
            bin=alt.Bin(maxbins=50),
            title=selected_label,
        ),
        y=alt.Y("count()", title="Number of Cells"),
        color=alt.value("#3182bd"),
        tooltip=[
            alt.Tooltip("value:Q", title=selected_label, bin=alt.Bin(maxbins=50)),
            alt.Tooltip("count()", title="Count"),
        ],
    )
    .properties(height=350)
)

st.altair_chart(histogram, use_container_width=True)

st.divider()

# ---------------------------------------------------------------------------
# DBSCAN cluster summary table
# ---------------------------------------------------------------------------
st.subheader("DBSCAN Cluster Summary")
st.markdown(
    "Mean value of each complexity index per DBSCAN cluster. "
    "Cluster -1 represents noise/outlier cells."
)

index_cols = list(INDEX_COLUMNS.keys())
cluster_summary = (
    df.groupby("cluster_dbscan")[index_cols]
    .agg(["count", "mean"])
)

# Flatten the multi-level columns and build a clean table
summary_rows = []
for cluster_id in sorted(df["cluster_dbscan"].unique()):
    cluster_data = df[df["cluster_dbscan"] == cluster_id]
    row = {
        "Cluster": CLUSTER_LABELS.get(cluster_id, f"Cluster {cluster_id}"),
        "DBSCAN ID": cluster_id,
        "Cell Count": len(cluster_data),
    }
    for col in index_cols:
        row[INDEX_COLUMNS[col]] = round(cluster_data[col].mean(), 4)
    summary_rows.append(row)

summary_df = pd.DataFrame(summary_rows)

# Style the table: highlight the highest mean in each index column
def highlight_max(s):
    """Bold-highlight the maximum value in each column."""
    is_max = s == s.max()
    return ["font-weight: bold" if v else "" for v in is_max]

styled_summary = summary_df.style.apply(
    highlight_max,
    subset=[INDEX_COLUMNS[c] for c in index_cols],
)

st.dataframe(styled_summary, use_container_width=True, hide_index=True)

st.divider()

# ---------------------------------------------------------------------------
# Cross-index correlation (bonus)
# ---------------------------------------------------------------------------
st.subheader("Index Correlation Matrix")
st.markdown(
    "Pearson correlation between the six complexity indices across all grid cells."
)

corr_df = df[index_cols].corr().round(3)
corr_df.index = [INDEX_COLUMNS[c] for c in corr_df.index]
corr_df.columns = [INDEX_COLUMNS[c] for c in corr_df.columns]

st.dataframe(
    corr_df.style.background_gradient(cmap="RdBu_r", vmin=-1, vmax=1),
    use_container_width=True,
)

# ---------------------------------------------------------------------------
# Footer
# ---------------------------------------------------------------------------
st.divider()
st.caption(
    f"Data source: msp_tool.db | "
    f"Total grid cells: {len(df):,} | "
    f"Index shown: {selected_label}"
)
