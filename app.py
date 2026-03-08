"""
MSP Decision Support Tool — Main Streamlit Application
=======================================================
Entry point: streamlit run app.py

Multipage app with sidebar navigation. The home page (Dashboard) provides
an overview of the Turkish coastal MSP analysis: key metrics, study-area map,
and the 6-step workflow description.
"""

import sqlite3
from pathlib import Path

import streamlit as st
import pandas as pd
import pydeck as pdk

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="MSP Decision Support Tool",
    page_icon=":ocean:",
    layout="wide",
    initial_sidebar_state="expanded",
)

DB_PATH = Path(__file__).resolve().parent / "database" / "msp_tool.db"

# Cluster colour palette (DBSCAN labels -> RGBA)
CLUSTER_COLORS = {
    -1: [160, 160, 160, 180],   # Noise — grey
    0:  [31, 119, 180, 180],    # Cluster 0 — blue
    1:  [255, 127, 14, 180],    # Cluster 1 — orange
    2:  [44, 160, 44, 180],     # Cluster 2 — green
    3:  [214, 39, 40, 180],     # Cluster 3 — red
    4:  [148, 103, 189, 180],   # Cluster 4 — purple
    5:  [140, 86, 75, 180],     # Cluster 5 — brown
}

CLUSTER_LABELS = {
    -1: "Noise / Outlier",
    0:  "Low Complexity",
    1:  "High Complexity",
    2:  "Moderate Complexity",
    3:  "Cluster 3",
    4:  "Cluster 4",
    5:  "Cluster 5",
}

# ---------------------------------------------------------------------------
# Database helper
# ---------------------------------------------------------------------------
@st.cache_resource
def get_connection():
    """Return a shared read-only SQLite connection."""
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


@st.cache_data(ttl=600)
def run_query(sql: str, params: tuple = ()) -> pd.DataFrame:
    """Execute *sql* and return the result as a DataFrame."""
    conn = get_connection()
    return pd.read_sql_query(sql, conn, params=params)


# ---------------------------------------------------------------------------
# Sidebar — page navigation
# ---------------------------------------------------------------------------
with st.sidebar:
    st.title("MSP Tool")
    st.caption("AI-Driven Decision Support for Marine Spatial Planning")
    st.divider()
    st.caption("Conference Paper Demo  \n30th AEIPRO Congress, 2026")


# ===================================================================
# DASHBOARD (Home page)
# ===================================================================
st.title("AI-Driven MSP Decision Support Tool")
st.markdown(
    "### Turkish Coastal Waters — Systematic Review & Planning"
)
st.markdown(
    "This tool integrates **NLP-based knowledge extraction** from 286 marine "
    "spatial planning documents with **geospatial coastal complexity analysis** "
    "of the entire Turkish coastline, producing an evidence-based decision "
    "support system for marine spatial planners."
)

st.divider()

# ---------------------------------------------------------------------------
# Key Metrics
# ---------------------------------------------------------------------------
st.subheader("Key Metrics")

# Pull live counts from the database
n_extractions = run_query("SELECT COUNT(*) AS n FROM extractions").iloc[0]["n"]
n_documents   = run_query("SELECT COUNT(*) AS n FROM documents").iloc[0]["n"]
n_grid_cells  = run_query("SELECT COUNT(*) AS n FROM grid_cells").iloc[0]["n"]
n_clusters    = run_query(
    "SELECT COUNT(DISTINCT cluster_dbscan) AS n FROM grid_cells "
    "WHERE cluster_dbscan >= 0"
).iloc[0]["n"]
n_opp_cells   = run_query(
    "SELECT COUNT(*) AS n FROM grid_cells WHERE any_new_use = 1"
).iloc[0]["n"]

col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("NLP Extractions",   f"{int(n_extractions):,}")
col2.metric("Documents Analysed", f"{int(n_documents):,}")
col3.metric("Grid Cells",         f"{int(n_grid_cells):,}")
col4.metric("Coastal Clusters",   f"{int(n_clusters)}")
col5.metric("Opportunity Zones",  f"{int(n_opp_cells):,} cells")

st.divider()

# ---------------------------------------------------------------------------
# Study Area Map
# ---------------------------------------------------------------------------
st.subheader("Study Area — Turkish Coastal Waters")

# Load grid-cell centroids with cluster labels
cells_df = run_query(
    "SELECT centroid_lon, centroid_lat, cluster_dbscan FROM grid_cells"
)

# Map cluster id -> colour
cells_df["color"] = cells_df["cluster_dbscan"].map(CLUSTER_COLORS)
# Fallback for any unmapped cluster
cells_df["color"] = cells_df["color"].apply(
    lambda c: c if isinstance(c, list) else [200, 200, 200, 150]
)
cells_df["cluster_label"] = cells_df["cluster_dbscan"].map(CLUSTER_LABELS).fillna("Unknown")

# Compute centre of the study area for initial view
centre_lat = cells_df["centroid_lat"].mean()
centre_lon = cells_df["centroid_lon"].mean()

view_state = pdk.ViewState(
    latitude=centre_lat,
    longitude=centre_lon,
    zoom=5.3,
    pitch=0,
)

scatter_layer = pdk.Layer(
    "ScatterplotLayer",
    data=cells_df,
    get_position=["centroid_lon", "centroid_lat"],
    get_fill_color="color",
    get_radius=2500,
    pickable=True,
    opacity=0.7,
    radius_min_pixels=1,
    radius_max_pixels=6,
)

tooltip = {
    "html": (
        "<b>Cluster:</b> {cluster_label}<br/>"
        "<b>DBSCAN ID:</b> {cluster_dbscan}<br/>"
        "<b>Lon:</b> {centroid_lon}<br/>"
        "<b>Lat:</b> {centroid_lat}"
    ),
    "style": {"backgroundColor": "#2b2b2b", "color": "white", "fontSize": "12px"},
}

deck = pdk.Deck(
    layers=[scatter_layer],
    initial_view_state=view_state,
    tooltip=tooltip,
    map_style="mapbox://styles/mapbox/dark-v10",
)

st.pydeck_chart(deck, use_container_width=True)

# Legend
legend_cols = st.columns(len(CLUSTER_COLORS))
for idx, (cid, rgba) in enumerate(sorted(CLUSTER_COLORS.items())):
    label = CLUSTER_LABELS.get(cid, f"Cluster {cid}")
    hex_color = "#{:02x}{:02x}{:02x}".format(rgba[0], rgba[1], rgba[2])
    count = int((cells_df["cluster_dbscan"] == cid).sum())
    if count > 0:
        legend_cols[idx].markdown(
            f"<span style='color:{hex_color}; font-size:20px;'>&#9632;</span> "
            f"**{label}** ({count:,})",
            unsafe_allow_html=True,
        )

st.divider()

# ---------------------------------------------------------------------------
# Extraction Category Breakdown (compact bar chart)
# ---------------------------------------------------------------------------
st.subheader("Knowledge Extraction Summary")

cat_df = run_query(
    "SELECT category, COUNT(*) AS count FROM extractions "
    "GROUP BY category ORDER BY count DESC"
)

col_chart, col_table = st.columns([2, 1])
with col_chart:
    st.bar_chart(cat_df.set_index("category")["count"], use_container_width=True)
with col_table:
    st.dataframe(
        cat_df.rename(columns={"category": "Category", "count": "Extractions"}),
        hide_index=True,
        use_container_width=True,
    )

st.divider()

# ---------------------------------------------------------------------------
# 6-Step Workflow
# ---------------------------------------------------------------------------
st.subheader("Integrated 6-Step Workflow")

steps = [
    (
        "1. Systematic Knowledge Extraction",
        "AI-powered NLP pipeline processes 286 marine spatial planning documents "
        "(248 Q1 research articles + 38 Turkish legal texts) using 21 regex-based "
        "extractors with multi-stage false-positive filtering. Achieves 0.886 macro "
        "precision across 18 validated categories.",
    ),
    (
        "2. Legal Framework Analysis",
        "Turkish maritime laws are parsed to build a **permission matrix** "
        "(6 zones x 10 uses) and a **compatibility matrix** (10 uses pairwise). "
        "Each cell carries evidence tags ([E]xtracted, [L]egal inference, "
        "[I]nferred) traceable to source legislation.",
    ),
    (
        "3. Coastal Complexity Characterisation",
        "13,583 grid cells covering the entire Turkish coastline are characterised "
        "by 22 features spanning bathymetry, oceanography, human activities, and "
        "legal constraints. DBSCAN clustering identifies distinct coastal typologies.",
    ),
    (
        "4. Conflict & Compatibility Assessment",
        "The COEXIST framework scores pairwise use interactions (0-6 scale). "
        "Conflict hotspots are mapped spatially, highlighting areas where multiple "
        "incompatible uses overlap.",
    ),
    (
        "5. Opportunity Zone Identification",
        "Grid cells are screened for suitability across 5 new use categories "
        "(fixed wind, floating wind, aquaculture, tourism, conservation). "
        "Cells meeting threshold criteria are flagged as opportunity zones.",
    ),
    (
        "6. Scenario Planning & Decision Support",
        "Experts can adjust permission and compatibility matrices, re-run "
        "suitability analyses, and compare scenarios (BAU, Conservation-first, "
        "Economy-first, Balanced, AI-Optimized) with transparent evidence trails.",
    ),
]

for title, description in steps:
    with st.expander(title, expanded=False):
        st.markdown(description)

st.divider()

# ---------------------------------------------------------------------------
# Footer
# ---------------------------------------------------------------------------
st.caption(
    "MSP Decision Support Tool | 30th Intl Congress on Project Management "
    "and Engineering, Castellon 2026 | Mateo-Fouz Varela, Khan, Carballo, "
    "Alvarez, Marey-Perez"
)
