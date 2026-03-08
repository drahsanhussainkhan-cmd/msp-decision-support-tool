"""
Cell-Level Audit Trail
=======================
Full traceability page: enter a cell ID and inspect every layer of the
MSP decision chain for that specific grid cell.

Shows:
1. Cell location and basic physical properties
2. Zone memberships (from cell_zone_membership)
3. Per-zone permission matrix (allowed / restricted / prohibited)
4. The 5 complexity index values
5. DBSCAN cluster assignment
6. Opportunity zone suitability flags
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

INDEX_COLUMNS = {
    "use_intensity": "Use Intensity",
    "conflict_potential": "Conflict Potential",
    "ecological_sensitivity": "Ecological Sensitivity",
    "socioeconomic_pressure": "Socioeconomic Pressure",
    "legal_constraint": "Legal Constraint",
    "overall_complexity": "Overall Complexity",
}

SUITABILITY_COLUMNS = {
    "wind_fixed_suitable": "Offshore Wind (Fixed)",
    "wind_floating_suitable": "Offshore Wind (Floating)",
    "aquaculture_suitable": "Aquaculture",
    "tourism_suitable": "Tourism",
    "conservation_suitable": "Conservation",
}

PHYSICAL_COLUMNS = {
    "depth_mean": ("Depth (m)", 1),
    "slope_mean": ("Slope (deg)", 2),
    "wave_height_mean": ("Wave Height (m)", 3),
    "current_speed_mean": ("Current Speed (m/s)", 3),
    "sst_mean": ("SST (C)", 2),
    "shipping_density": ("Shipping Density", 1),
    "fishing_effort": ("Fishing Effort", 1),
    "aquaculture_presence": ("Aquaculture Presence", 2),
    "tourism_infrastructure": ("Tourism Infrastructure", 2),
    "port_proximity_km": ("Port Proximity (km)", 1),
    "mpa_overlap": ("MPA Overlap", 2),
    "mpa_proximity_km": ("MPA Proximity (km)", 1),
    "coastal_population_density": ("Coastal Population Density", 1),
    "habitat_type_diversity": ("Habitat Diversity", 2),
}

ZONE_LABELS = {
    "territorial_sea": "Territorial Sea",
    "eez": "EEZ",
    "contiguous_zone": "Contiguous Zone",
    "mpa": "MPA",
    "coastal_50m": "Coastal 50 m",
    "coastal_100m": "Coastal 100 m",
}

CLUSTER_LABELS = {
    -1: "Noise / Outlier",
    0: "Low Complexity",
    1: "High Complexity",
    2: "Moderate Complexity",
}

STATUS_COLORS = {
    "allowed": "#2e7d32",
    "restricted": "#f57f17",
    "prohibited": "#c62828",
}


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------
def get_connection():
    """Return a fresh sqlite3 connection."""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def load_cell(cell_id: str) -> pd.DataFrame:
    """Load a single grid cell by ID."""
    conn = get_connection()
    df = pd.read_sql_query(
        "SELECT * FROM grid_cells WHERE cell_id = ?", conn, params=(cell_id,)
    )
    conn.close()
    return df


def load_zone_memberships(cell_id: str) -> pd.DataFrame:
    """Load zone memberships for a cell."""
    conn = get_connection()
    df = pd.read_sql_query(
        "SELECT zone, overlap_fraction FROM cell_zone_membership "
        "WHERE cell_id = ? ORDER BY overlap_fraction DESC",
        conn,
        params=(cell_id,),
    )
    conn.close()
    return df


def load_permissions_for_zones(zones: list) -> pd.DataFrame:
    """Load permission matrix rows for the given zones."""
    if not zones:
        return pd.DataFrame()
    conn = get_connection()
    placeholders = ",".join(["?"] * len(zones))
    df = pd.read_sql_query(
        f"SELECT zone, use_type, status, evidence_tag, law_reference "
        f"FROM permission_matrix WHERE zone IN ({placeholders}) "
        f"ORDER BY zone, use_type",
        conn,
        params=zones,
    )
    conn.close()
    return df


@st.cache_data(ttl=300)
def load_all_cell_ids() -> list:
    """Load all cell IDs for the autocomplete helper."""
    conn = get_connection()
    df = pd.read_sql_query("SELECT cell_id FROM grid_cells ORDER BY cell_id", conn)
    conn.close()
    return df["cell_id"].tolist()


# ---------------------------------------------------------------------------
# Page setup
# ---------------------------------------------------------------------------
try:
    st.set_page_config(
        page_title="Cell-Level Audit Trail",
        page_icon=":mag_right:",
        layout="wide",
    )
except st.errors.StreamlitAPIException:
    pass

st.title("Cell-Level Audit Trail")
st.markdown(
    "Trace the full decision chain for any individual grid cell. "
    "Enter a cell ID to inspect its physical properties, zone memberships, "
    "legal permissions, complexity indices, cluster assignment, and "
    "suitability for new marine uses."
)

st.divider()

# ---------------------------------------------------------------------------
# Cell ID input
# ---------------------------------------------------------------------------
all_ids = load_all_cell_ids()
n_cells = len(all_ids)

st.subheader("Select a Grid Cell")

col_input, col_help = st.columns([2, 3])

with col_input:
    cell_id_input = st.text_input(
        "Cell ID",
        value="CELL_000000",
        help=f"Enter a cell ID in the format CELL_XXXXXX (0 to {n_cells - 1:,})",
        placeholder="CELL_000000",
    )

with col_help:
    st.markdown(
        f"**{n_cells:,}** cells available. "
        f"Valid range: `CELL_000000` to `{all_ids[-1] if all_ids else 'N/A'}`."
    )
    # Quick jump via number input
    cell_num = st.number_input(
        "Or enter cell number",
        min_value=0,
        max_value=n_cells - 1 if n_cells > 0 else 0,
        value=0,
        step=1,
        help="Numeric index; the page will format it as CELL_XXXXXX.",
    )
    cell_id_from_number = f"CELL_{cell_num:06d}"

# Determine which cell to look up
cell_id = cell_id_input.strip().upper()
# If the user changed the number input, prefer that
if cell_id_from_number != "CELL_000000" and cell_id == "CELL_000000":
    cell_id = cell_id_from_number
elif cell_id_from_number != "CELL_000000" and cell_id != cell_id_from_number:
    # Both changed — text input takes priority if non-default
    pass

st.divider()

# ---------------------------------------------------------------------------
# Load cell data
# ---------------------------------------------------------------------------
cell_df = load_cell(cell_id)

if cell_df.empty:
    st.error(
        f"Cell `{cell_id}` not found in the database. "
        f"Please enter a valid cell ID (e.g., CELL_000100)."
    )
    st.stop()

cell = cell_df.iloc[0]

# ---------------------------------------------------------------------------
# Section 1: Location and mini-map
# ---------------------------------------------------------------------------
st.subheader(f"1. Cell Location: {cell_id}")

loc_col1, loc_col2 = st.columns([1, 2])

with loc_col1:
    st.markdown(f"**Longitude:** {cell['centroid_lon']:.6f}")
    st.markdown(f"**Latitude:** {cell['centroid_lat']:.6f}")
    st.markdown(f"**Depth:** {cell['depth_mean']:.1f} m")
    st.markdown(f"**SST:** {cell['sst_mean']:.2f} C")

with loc_col2:
    # Mini pydeck map centred on this cell
    point_df = pd.DataFrame({
        "lon": [cell["centroid_lon"]],
        "lat": [cell["centroid_lat"]],
        "cell_id": [cell_id],
    })

    mini_view = pdk.ViewState(
        latitude=float(cell["centroid_lat"]),
        longitude=float(cell["centroid_lon"]),
        zoom=7,
        pitch=0,
    )

    mini_layer = pdk.Layer(
        "ScatterplotLayer",
        data=point_df,
        get_position=["lon", "lat"],
        get_fill_color=[255, 0, 0, 220],
        get_radius=5000,
        pickable=True,
        radius_min_pixels=6,
        radius_max_pixels=15,
    )

    mini_tooltip = {
        "html": "<b>{cell_id}</b>",
        "style": {"backgroundColor": "#333", "color": "white"},
    }

    mini_deck = pdk.Deck(
        layers=[mini_layer],
        initial_view_state=mini_view,
        tooltip=mini_tooltip,
        map_style="light",
    )

    st.pydeck_chart(mini_deck, use_container_width=True)

# Physical properties table
st.markdown("**Physical and Environmental Properties**")
prop_data = []
for col_name, (label, decimals) in PHYSICAL_COLUMNS.items():
    val = cell.get(col_name)
    if val is not None and pd.notna(val):
        prop_data.append({"Property": label, "Value": round(float(val), decimals)})
    else:
        prop_data.append({"Property": label, "Value": "N/A"})

prop_df = pd.DataFrame(prop_data)

# Display in two columns for compactness
prop_col1, prop_col2 = st.columns(2)
half = len(prop_data) // 2
with prop_col1:
    st.dataframe(
        prop_df.iloc[:half + 1],
        use_container_width=True,
        hide_index=True,
    )
with prop_col2:
    st.dataframe(
        prop_df.iloc[half + 1:],
        use_container_width=True,
        hide_index=True,
    )

st.divider()

# ---------------------------------------------------------------------------
# Section 2: Zone memberships
# ---------------------------------------------------------------------------
st.subheader("2. Zone Memberships")

zones_df = load_zone_memberships(cell_id)

if zones_df.empty:
    st.info(f"Cell {cell_id} has no zone memberships recorded.")
else:
    zones_display = zones_df.copy()
    zones_display["Zone Label"] = zones_display["zone"].map(ZONE_LABELS).fillna(
        zones_display["zone"]
    )
    zones_display["Overlap (%)"] = (zones_display["overlap_fraction"] * 100).round(1)
    st.dataframe(
        zones_display[["Zone Label", "zone", "Overlap (%)"]].rename(
            columns={"zone": "Zone Key"}
        ),
        use_container_width=True,
        hide_index=True,
    )

st.divider()

# ---------------------------------------------------------------------------
# Section 3: Per-zone permissions
# ---------------------------------------------------------------------------
st.subheader("3. Use Permissions by Zone")

if zones_df.empty:
    st.info("No zone memberships -- cannot display permissions.")
else:
    cell_zones = zones_df["zone"].tolist()
    perm_df = load_permissions_for_zones(cell_zones)

    if perm_df.empty:
        st.info("No permission data found for the zones this cell belongs to.")
    else:
        # Pivot: rows=use_type, cols=zone, values=status
        perm_pivot = perm_df.pivot(index="use_type", columns="zone", values="status")
        # Reorder columns to match the cell's zones
        ordered_zones = [z for z in cell_zones if z in perm_pivot.columns]
        perm_pivot = perm_pivot.reindex(columns=ordered_zones)

        # Human-readable labels
        perm_display = perm_pivot.copy()
        perm_display.index = [
            u.replace("_", " ").title() for u in perm_display.index
        ]
        perm_display.columns = [
            ZONE_LABELS.get(z, z) for z in perm_display.columns
        ]

        # Style: colour cells by status
        def style_status(val):
            if val == "allowed":
                return "background-color: #c8e6c9; color: #1b5e20;"
            elif val == "restricted":
                return "background-color: #fff9c4; color: #f57f17;"
            elif val == "prohibited":
                return "background-color: #ffcdd2; color: #b71c1c;"
            return ""

        styled_perm = perm_display.style.map(style_status)
        st.dataframe(styled_perm, use_container_width=True)

        # Legend
        leg_cols = st.columns(3)
        for i, (status, color) in enumerate(STATUS_COLORS.items()):
            leg_cols[i].markdown(
                f'<span style="display:inline-block;width:14px;height:14px;'
                f'background:{color};border-radius:2px;"></span> '
                f'**{status.title()}**',
                unsafe_allow_html=True,
            )

st.divider()

# ---------------------------------------------------------------------------
# Section 4: Complexity indices
# ---------------------------------------------------------------------------
st.subheader("4. Complexity Index Values")

index_data = []
for col_name, label in INDEX_COLUMNS.items():
    val = cell.get(col_name)
    if val is not None and pd.notna(val):
        index_data.append({"Index": label, "Value": round(float(val), 4)})
    else:
        index_data.append({"Index": label, "Value": 0.0})

index_df = pd.DataFrame(index_data)

idx_col1, idx_col2 = st.columns([1, 2])

with idx_col1:
    st.dataframe(index_df, use_container_width=True, hide_index=True)

with idx_col2:
    # Radar-like bar chart of the indices
    radar_chart = (
        alt.Chart(index_df)
        .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
        .encode(
            x=alt.X("Value:Q", title="Index Value", scale=alt.Scale(domain=[0, 1])),
            y=alt.Y("Index:N", sort=None, title=""),
            color=alt.Color(
                "Index:N",
                legend=None,
                scale=alt.Scale(scheme="tableau10"),
            ),
            tooltip=[
                alt.Tooltip("Index:N"),
                alt.Tooltip("Value:Q", format=".4f"),
            ],
        )
        .properties(height=220)
    )
    st.altair_chart(radar_chart, use_container_width=True)

st.divider()

# ---------------------------------------------------------------------------
# Section 5: Cluster assignment
# ---------------------------------------------------------------------------
st.subheader("5. DBSCAN Cluster Assignment")

cluster_id = int(cell["cluster_dbscan"])
cluster_label = CLUSTER_LABELS.get(cluster_id, f"Cluster {cluster_id}")
kmeans_id = int(cell["cluster_kmeans"])

cl_col1, cl_col2, cl_col3 = st.columns(3)
cl_col1.metric("DBSCAN Cluster ID", cluster_id)
cl_col2.metric("DBSCAN Label", cluster_label)
cl_col3.metric("K-Means Cluster ID", kmeans_id)

st.divider()

# ---------------------------------------------------------------------------
# Section 6: Opportunity zone suitability
# ---------------------------------------------------------------------------
st.subheader("6. Opportunity Zone Suitability")

suit_data = []
for col_name, label in SUITABILITY_COLUMNS.items():
    val = cell.get(col_name)
    is_suitable = bool(val) if val is not None else False
    suit_data.append({
        "Use Type": label,
        "Suitable": "Yes" if is_suitable else "No",
        "Flag": int(is_suitable),
    })

suit_df = pd.DataFrame(suit_data)

n_suitable = int(cell.get("n_suitable_uses", 0))
any_suitable = bool(cell.get("any_new_use", 0))

suit_col1, suit_col2 = st.columns([1, 2])

with suit_col1:
    st.metric("Total Suitable Uses", n_suitable)
    st.metric("Any New Use Possible", "Yes" if any_suitable else "No")

with suit_col2:
    # Colour-coded suitability table
    def style_suitability(val):
        if val == "Yes":
            return "background-color: #c8e6c9; color: #1b5e20; font-weight: bold;"
        elif val == "No":
            return "background-color: #ffcdd2; color: #b71c1c;"
        return ""

    styled_suit = (
        suit_df[["Use Type", "Suitable"]]
        .style.map(style_suitability, subset=["Suitable"])
    )
    st.dataframe(styled_suit, use_container_width=True, hide_index=True)

# ---------------------------------------------------------------------------
# Footer
# ---------------------------------------------------------------------------
st.divider()
st.caption(
    f"Cell-Level Audit Trail | Cell: {cell_id} | "
    f"Cluster: {cluster_label} (DBSCAN={cluster_id}) | "
    f"Suitable uses: {n_suitable}"
)
