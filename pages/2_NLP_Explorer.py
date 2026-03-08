"""
NLP Knowledge Extraction Explorer
==================================
Interactive exploration of the 18-category NLP extraction results
from the MSP corpus (273 documents, bilingual EN/TR).

Sidebar filters let users slice by category, document type, and
confidence threshold.  The main panel shows summary metrics,
a category bar chart, a filterable data table, and a category
distribution donut chart.
"""

import sqlite3
from pathlib import Path

import pandas as pd
import streamlit as st
import altair as alt

# ---------------------------------------------------------------------------
# Database connection
# ---------------------------------------------------------------------------
DB_PATH = Path(__file__).resolve().parent.parent / "database" / "msp_tool.db"


@st.cache_data(ttl=300)
def load_extractions() -> pd.DataFrame:
    """Load all extractions joined with document metadata."""
    conn = sqlite3.connect(str(DB_PATH))
    query = """
        SELECT
            e.id,
            e.document_id,
            e.category,
            e.text        AS exact_text,
            e.confidence,
            e.page_number,
            e.context,
            e.source_file,
            d.doc_type
        FROM extractions e
        LEFT JOIN documents d ON e.document_id = d.id
    """
    df = pd.read_sql_query(query, conn)
    conn.close()
    return df


# ---------------------------------------------------------------------------
# Page configuration
# ---------------------------------------------------------------------------
try:
    st.set_page_config(
        page_title="NLP Knowledge Extraction Explorer",
        page_icon=":mag:",
        layout="wide",
    )
except st.errors.StreamlitAPIException:
    pass

st.title("NLP Knowledge Extraction Explorer")
st.markdown(
    "Browse, filter, and visualise the knowledge extractions produced by "
    "the AI-driven NLP pipeline across the full MSP corpus."
)

# ---------------------------------------------------------------------------
# Load data
# ---------------------------------------------------------------------------
df_all = load_extractions()

if df_all.empty:
    st.warning("No extraction data found in the database. Please run the database initialisation script first.")
    st.stop()

# ---------------------------------------------------------------------------
# Sidebar filters
# ---------------------------------------------------------------------------
st.sidebar.header("Filters")

# 1. Category multi-select
all_categories = sorted(df_all["category"].dropna().unique().tolist())
selected_categories = st.sidebar.multiselect(
    "Category",
    options=all_categories,
    default=all_categories,
    help="Select one or more extraction categories to display.",
)

# 2. Document type filter
doc_types = sorted(df_all["doc_type"].dropna().unique().tolist())
selected_doc_types = st.sidebar.multiselect(
    "Document type",
    options=doc_types,
    default=doc_types,
    help="Filter by research papers or legal documents.",
)

# 3. Confidence slider
min_conf, max_conf = st.sidebar.slider(
    "Confidence range",
    min_value=0.0,
    max_value=1.0,
    value=(0.0, 1.0),
    step=0.05,
    help="Only show extractions within this confidence range.",
)

# ---------------------------------------------------------------------------
# Apply filters
# ---------------------------------------------------------------------------
mask = (
    df_all["category"].isin(selected_categories)
    & df_all["doc_type"].isin(selected_doc_types)
    & df_all["confidence"].between(min_conf, max_conf)
)
df = df_all.loc[mask].copy()

# ---------------------------------------------------------------------------
# Summary metrics
# ---------------------------------------------------------------------------
st.markdown("---")
col1, col2, col3, col4 = st.columns(4)
col1.metric("Total extractions", f"{len(df):,}")
col2.metric("Unique documents", f"{df['source_file'].nunique():,}")
col3.metric("Categories shown", f"{df['category'].nunique()}")
col4.metric(
    "Mean confidence",
    f"{df['confidence'].mean():.3f}" if not df.empty else "N/A",
)

# ---------------------------------------------------------------------------
# Bar chart -- extraction count per category
# ---------------------------------------------------------------------------
st.markdown("---")
st.subheader("Extractions per Category")

if not df.empty:
    cat_counts = (
        df.groupby("category", as_index=False)
        .size()
        .rename(columns={"size": "count"})
        .sort_values("count", ascending=False)
    )

    bar_chart = (
        alt.Chart(cat_counts)
        .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
        .encode(
            x=alt.X("count:Q", title="Number of Extractions"),
            y=alt.Y("category:N", sort="-x", title="Category"),
            color=alt.Color(
                "category:N",
                legend=None,
                scale=alt.Scale(scheme="tableau20"),
            ),
            tooltip=[
                alt.Tooltip("category:N", title="Category"),
                alt.Tooltip("count:Q", title="Count"),
            ],
        )
        .properties(height=max(400, len(cat_counts) * 28))
    )
    st.altair_chart(bar_chart, use_container_width=True)
else:
    st.info("No extractions match the current filters.")

# ---------------------------------------------------------------------------
# Category Distribution -- donut chart
# ---------------------------------------------------------------------------
st.markdown("---")
st.subheader("Category Distribution")

if not df.empty:
    donut_data = (
        df.groupby("category", as_index=False)
        .size()
        .rename(columns={"size": "count"})
    )
    donut_data["percentage"] = (
        donut_data["count"] / donut_data["count"].sum() * 100
    ).round(1)

    donut_chart = (
        alt.Chart(donut_data)
        .mark_arc(innerRadius=60, outerRadius=140, stroke="#fff", strokeWidth=2)
        .encode(
            theta=alt.Theta("count:Q"),
            color=alt.Color(
                "category:N",
                scale=alt.Scale(scheme="tableau20"),
                legend=alt.Legend(title="Category", columns=2),
            ),
            tooltip=[
                alt.Tooltip("category:N", title="Category"),
                alt.Tooltip("count:Q", title="Count"),
                alt.Tooltip("percentage:Q", title="Share (%)", format=".1f"),
            ],
        )
        .properties(width=500, height=400)
    )
    st.altair_chart(donut_chart, use_container_width=True)
else:
    st.info("No extractions match the current filters.")

# ---------------------------------------------------------------------------
# Data table with row selection
# ---------------------------------------------------------------------------
st.markdown("---")
st.subheader("Filtered Extractions")

if not df.empty:
    display_df = df[["category", "exact_text", "confidence", "source_file"]].copy()
    display_df = display_df.reset_index(drop=True)
    display_df.columns = ["Category", "Text", "Confidence", "Source File"]

    # Use st.dataframe with selection enabled for row click
    event = st.dataframe(
        display_df,
        use_container_width=True,
        hide_index=False,
        height=450,
        on_select="rerun",
        selection_mode="single-row",
    )

    # Show context when a row is selected
    selected_rows = event.selection.rows if event and event.selection else []
    if selected_rows:
        sel_idx = selected_rows[0]
        sel_row = df.iloc[sel_idx]
        st.markdown("---")
        st.subheader("Extraction Detail")
        detail_col1, detail_col2 = st.columns(2)
        with detail_col1:
            st.markdown(f"**Category:** `{sel_row['category']}`")
            st.markdown(f"**Confidence:** {sel_row['confidence']:.3f}")
            st.markdown(f"**Source:** {sel_row['source_file']}")
            if pd.notna(sel_row.get("page_number")):
                st.markdown(f"**Page:** {int(sel_row['page_number'])}")
            st.markdown(f"**Document type:** {sel_row['doc_type']}")
        with detail_col2:
            st.markdown("**Extracted text:**")
            st.info(sel_row["exact_text"])
            if sel_row.get("context") and pd.notna(sel_row["context"]):
                st.markdown("**Surrounding context:**")
                st.text_area(
                    "Context",
                    value=sel_row["context"],
                    height=200,
                    disabled=True,
                    label_visibility="collapsed",
                )
            else:
                st.caption("No surrounding context stored for this extraction.")
else:
    st.info("No extractions match the current filters. Adjust the sidebar filters.")

# ---------------------------------------------------------------------------
# Footer
# ---------------------------------------------------------------------------
st.markdown("---")
st.caption(
    f"Data source: msp_tool.db | "
    f"Total records in database: {len(df_all):,} | "
    f"Showing: {len(df):,} after filters"
)
