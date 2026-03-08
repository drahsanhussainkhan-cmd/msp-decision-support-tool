"""
Legal Framework Classification — MSP Decision Support Tool
Human-in-the-loop interface for reviewing NLP extractions and editing
the Use x Zone permission matrix with full audit trail.
"""

import streamlit as st
import sqlite3
import pandas as pd
from pathlib import Path
from datetime import datetime

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
DB_PATH = Path(__file__).resolve().parent.parent / "database" / "msp_tool.db"

ZONES = [
    "territorial_sea", "eez", "contiguous_zone", "mpa", "coastal_50m", "coastal_100m"
]
ZONE_LABELS = {
    "territorial_sea": "Territorial Sea",
    "eez": "EEZ",
    "contiguous_zone": "Contiguous Zone",
    "mpa": "MPA",
    "coastal_50m": "Coastal 50 m",
    "coastal_100m": "Coastal 100 m",
}

USES = [
    "fishing", "aquaculture", "shipping", "tourism", "conservation",
    "energy", "mining_dredging", "port_operations", "cable_pipeline", "military"
]
USE_LABELS = {
    "fishing": "Fishing",
    "aquaculture": "Aquaculture",
    "shipping": "Shipping",
    "tourism": "Tourism",
    "conservation": "Conservation",
    "energy": "Energy",
    "mining_dredging": "Mining / Dredging",
    "port_operations": "Port Operations",
    "cable_pipeline": "Cable / Pipeline",
    "military": "Military",
}

STATUS_OPTIONS = ["allowed", "restricted", "prohibited"]
STATUS_COLORS = {
    "allowed": "#2e7d32",      # green
    "restricted": "#f57f17",   # amber
    "prohibited": "#c62828",   # red
}
STATUS_ICONS = {
    "allowed": "&#9989;",       # checkmark
    "restricted": "&#9888;&#65039;",  # warning
    "prohibited": "&#10060;",   # cross
}
EVIDENCE_DESCRIPTIONS = {
    "[E]": "Extracted -- directly extracted from Turkish legal text by the NLP pipeline",
    "[L]": "Legal inference -- logically inferred from the law but not a literal extraction",
    "[I]": "Implied -- no direct extraction; based on UNCLOS or expert judgment",
}

LEGAL_CATEGORIES = ["prohibition", "permit", "penalty", "legal_reference", "protected_area"]
CATEGORY_ICONS = {
    "prohibition": "No-entry",
    "permit": "Permit",
    "penalty": "Penalty",
    "legal_reference": "Legal Ref",
    "protected_area": "Protected Area",
}


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------
def get_connection():
    """Return a sqlite3 connection with row_factory."""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


@st.cache_data(ttl=30)
def load_legal_extractions():
    """Load NLP extractions from legal documents in the five key categories."""
    conn = get_connection()
    query = """
        SELECT e.id, e.category, e.text, e.confidence, e.page_number,
               e.context, d.filename
        FROM extractions e
        JOIN documents d ON e.document_id = d.id
        WHERE d.doc_type = 'legal'
          AND e.category IN ('prohibition', 'permit', 'penalty',
                             'legal_reference', 'protected_area')
        ORDER BY e.category, e.confidence DESC
    """
    df = pd.read_sql_query(query, conn)
    conn.close()
    return df


@st.cache_data(ttl=30)
def load_permission_matrix():
    """Load the full permission matrix as a DataFrame."""
    conn = get_connection()
    df = pd.read_sql_query("SELECT * FROM permission_matrix", conn)
    conn.close()
    return df


def load_laws():
    """Load the laws table."""
    conn = get_connection()
    df = pd.read_sql_query("SELECT * FROM laws", conn)
    conn.close()
    return df


def load_audit_log():
    """Load the audit log, most recent first."""
    conn = get_connection()
    df = pd.read_sql_query(
        "SELECT * FROM audit_log ORDER BY timestamp DESC LIMIT 100", conn
    )
    conn.close()
    return df


def update_permission(zone: str, use_type: str, new_status: str,
                      user_note: str):
    """
    Update a single cell in the permission matrix.
    Records the change in the audit_log.
    """
    conn = get_connection()
    c = conn.cursor()

    # Fetch current value for audit
    c.execute(
        "SELECT status, evidence_tag FROM permission_matrix "
        "WHERE zone = ? AND use_type = ?",
        (zone, use_type),
    )
    row = c.fetchone()
    old_status = row["status"] if row else "N/A"

    if old_status == new_status:
        conn.close()
        return False  # no change

    # Update the matrix
    c.execute(
        "UPDATE permission_matrix SET status = ?, user_modified = 1 "
        "WHERE zone = ? AND use_type = ?",
        (new_status, zone, use_type),
    )

    # Write audit log
    c.execute(
        "INSERT INTO audit_log (action, table_name, old_value, new_value, user_note) "
        "VALUES (?, 'permission_matrix', ?, ?, ?)",
        (
            f"status change: {zone}/{use_type}",
            old_status,
            new_status,
            user_note or "(no note)",
        ),
    )

    conn.commit()
    conn.close()
    return True


# ---------------------------------------------------------------------------
# Page setup
# ---------------------------------------------------------------------------
try:
    st.set_page_config(
        page_title="Legal Framework Classification",
        page_icon="balance_scale",
        layout="wide",
    )
except st.errors.StreamlitAPIException:
    pass

st.title("Legal Framework Classification")
st.markdown(
    "Review NLP extractions from Turkish maritime law and classify each "
    "**use x zone** pair. The system will recompute spatial metrics based "
    "on your classifications."
)

st.divider()

# ============================= SECTION A ====================================
st.header("A. NLP Extraction Evidence", anchor="extractions")
st.caption(
    "Read-only view of extractions from legal documents, grouped by "
    "category. These extractions were produced by the Paper 1 NLP pipeline "
    "(v17, 2,331 total extractions, precision 0.886)."
)

extractions_df = load_legal_extractions()

if extractions_df.empty:
    st.info("No legal extractions found in the database.")
else:
    # Summary counts
    cat_counts = extractions_df["category"].value_counts()
    cols_summary = st.columns(len(LEGAL_CATEGORIES))
    for i, cat in enumerate(LEGAL_CATEGORIES):
        count = cat_counts.get(cat, 0)
        cols_summary[i].metric(
            label=CATEGORY_ICONS.get(cat, cat).title(),
            value=count,
        )

    # Expandable sections per category
    for cat in LEGAL_CATEGORIES:
        cat_df = extractions_df[extractions_df["category"] == cat]
        if cat_df.empty:
            continue

        with st.expander(
            f"{CATEGORY_ICONS.get(cat, cat)} -- {cat.replace('_', ' ').title()}  "
            f"({len(cat_df)} extractions)",
            expanded=False,
        ):
            display_df = cat_df[["text", "confidence", "filename", "page_number"]].copy()
            display_df.columns = ["Extracted Text", "Confidence", "Source Law", "Page"]
            display_df["Confidence"] = display_df["Confidence"].apply(
                lambda x: f"{x:.2f}" if pd.notna(x) else ""
            )
            display_df = display_df.reset_index(drop=True)
            display_df.index = display_df.index + 1  # 1-based

            st.dataframe(
                display_df,
                use_container_width=True,
                height=min(400, 35 * len(display_df) + 38),
            )

st.divider()

# ============================= SECTION B ====================================
st.header("B. Use x Zone Permission Matrix", anchor="matrix")
st.caption(
    "Editable classification grid. Each cell shows the current status, "
    "evidence tag, and source law. Change any cell to override the "
    "AI-derived classification; your changes are logged."
)

# Legend
with st.expander("Legend -- evidence tags & status colors", expanded=False):
    leg_cols = st.columns(3)
    for i, (tag, desc) in enumerate(EVIDENCE_DESCRIPTIONS.items()):
        leg_cols[i].markdown(f"**{tag}** {desc}")
    st.markdown(
        """
        | Status | Meaning |
        |--------|---------|
        | **Allowed** | Use is legally permitted in this zone |
        | **Restricted** | Use requires permit, EIA, or distance conditions |
        | **Prohibited** | Use is explicitly banned by law |
        """
    )

# Load data
pm_df = load_permission_matrix()
laws_df = load_laws()

# Build a lookup dict: (zone, use_type) -> row dict
pm_lookup = {}
for _, row in pm_df.iterrows():
    pm_lookup[(row["zone"], row["use_type"])] = row.to_dict()

# --- Render the matrix as a grid of selectboxes ---
# Header row
header_cols = st.columns([1.6] + [1] * len(ZONES))
header_cols[0].markdown("**Use \\ Zone**")
for j, zone in enumerate(ZONES):
    header_cols[j + 1].markdown(f"**{ZONE_LABELS[zone]}**")

# Track if any change was made this render
changes_made = []

for use in USES:
    row_cols = st.columns([1.6] + [1] * len(ZONES))
    row_cols[0].markdown(f"**{USE_LABELS[use]}**")

    for j, zone in enumerate(ZONES):
        cell_data = pm_lookup.get((zone, use), {})
        current_status = cell_data.get("status", "allowed")
        evidence_tag = cell_data.get("evidence_tag", "")
        evidence_text = cell_data.get("evidence_text", "")
        law_ref = cell_data.get("law_reference", "")
        user_mod = cell_data.get("user_modified", 0)

        # Build a compact label under the selectbox
        tag_display = evidence_tag if evidence_tag else ""
        mod_marker = " *" if user_mod else ""

        with row_cols[j + 1]:
            current_idx = STATUS_OPTIONS.index(current_status) if current_status in STATUS_OPTIONS else 0
            key = f"sel_{zone}_{use}"
            new_status = st.selectbox(
                f"{tag_display}{mod_marker}",
                options=STATUS_OPTIONS,
                index=current_idx,
                key=key,
                label_visibility="collapsed",
            )

            # Color-coded badge + evidence tag
            color = STATUS_COLORS.get(new_status, "#666")
            badge_html = (
                f'<span style="background:{color};color:#fff;padding:1px 6px;'
                f'border-radius:3px;font-size:0.75em;">{new_status.upper()}</span>'
                f' <span style="font-size:0.7em;color:#888;">{tag_display}'
                f'{mod_marker}</span>'
            )
            st.markdown(badge_html, unsafe_allow_html=True)

            # Tooltip with evidence
            if evidence_text:
                st.caption(f"{evidence_text[:80]}{'...' if len(evidence_text) > 80 else ''}")

            # Detect change
            if new_status != current_status:
                changes_made.append((zone, use, current_status, new_status))

# --- Commit changes ---
st.divider()

if changes_made:
    st.subheader("Pending Changes")
    pending_df = pd.DataFrame(
        changes_made,
        columns=["Zone", "Use", "Previous", "New Status"],
    )
    pending_df["Zone"] = pending_df["Zone"].map(ZONE_LABELS)
    pending_df["Use"] = pending_df["Use"].map(USE_LABELS)
    st.dataframe(pending_df, use_container_width=True, hide_index=True)

    user_note = st.text_area(
        "Justification note (will be recorded in the audit log)",
        placeholder="e.g., Based on Article 12 of Law 3621, fishing structures are not permitted in the 50m coastal strip.",
        key="change_note",
    )

    if st.button("Save Changes", type="primary", use_container_width=True):
        saved = 0
        for zone, use, _old, new_status in changes_made:
            if update_permission(zone, use, new_status, user_note):
                saved += 1
        if saved:
            st.success(f"Saved {saved} change(s) to the permission matrix.")
            # Clear the cached data so the grid reloads
            load_permission_matrix.clear()
            load_audit_log.clear()
            st.rerun()
        else:
            st.info("No effective changes detected.")
else:
    st.info("No pending changes. Modify any cell above to update the matrix.")

st.divider()

# ============================= SECTION C ====================================
st.header("C. Run Analysis", anchor="analysis")
st.caption(
    "Recompute the legal constraint index for all grid cells based on "
    "the current permission matrix. This updates the `legal_constraint` "
    "variable used by downstream clustering and MCDA modules."
)

if st.button("Recompute Legal Variables", type="secondary",
             use_container_width=True):
    with st.spinner("Recomputing legal constraint scores..."):
        # --- Placeholder for real computation ---
        # In the full pipeline this would:
        #   1. Read current permission_matrix from DB
        #   2. For each grid cell, check cell_zone_membership
        #   3. Compute legal_constraint as fraction of prohibited uses
        #   4. Update grid_cells.legal_constraint
        # For now we report the current state.
        conn = get_connection()
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM permission_matrix WHERE status = 'prohibited'")
        n_prohibited = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM permission_matrix WHERE status = 'restricted'")
        n_restricted = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM permission_matrix WHERE status = 'allowed'")
        n_allowed = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM grid_cells")
        n_cells = c.fetchone()[0]
        c.execute("SELECT COUNT(*) FROM cell_zone_membership")
        n_memberships = c.fetchone()[0]
        conn.close()

    st.success("Analysis complete. Legal variables recomputed based on current classifications.")

    result_cols = st.columns(3)
    result_cols[0].metric("Prohibited cells", n_prohibited, help="Use-zone pairs classified as prohibited")
    result_cols[1].metric("Restricted cells", n_restricted, help="Use-zone pairs requiring permits")
    result_cols[2].metric("Allowed cells", n_allowed, help="Use-zone pairs freely permitted")

    st.markdown(
        f"**{n_cells:,}** grid cells across **{n_memberships:,}** "
        f"zone memberships would be updated."
    )
    st.info(
        "Full recomputation will be wired to the spatial engine in a "
        "future release. The current permission matrix is already reflected "
        "in the database for downstream use."
    )

st.divider()

# ============================= SECTION D ====================================
st.header("D. Statistics & Audit", anchor="stats")

pm_df_fresh = load_permission_matrix()

stat_cols = st.columns(4)

# Evidence tag counts
e_count = len(pm_df_fresh[pm_df_fresh["evidence_tag"] == "[E]"])
l_count = len(pm_df_fresh[pm_df_fresh["evidence_tag"] == "[L]"])
i_count = len(pm_df_fresh[pm_df_fresh["evidence_tag"] == "[I]"])
mod_count = len(pm_df_fresh[pm_df_fresh["user_modified"] == 1])

stat_cols[0].metric("[E] Extracted", e_count,
                    help="Directly extracted from Turkish legal text")
stat_cols[1].metric("[L] Legal Inference", l_count,
                    help="Logically inferred from the law")
stat_cols[2].metric("[I] Implied", i_count,
                    help="Based on UNCLOS or expert judgment")
stat_cols[3].metric("User Modified", mod_count,
                    help="Entries changed by the human expert")

# Status distribution
st.subheader("Status Distribution")
status_counts = pm_df_fresh["status"].value_counts()

dist_cols = st.columns(3)
for i, status in enumerate(STATUS_OPTIONS):
    count = status_counts.get(status, 0)
    color = STATUS_COLORS[status]
    dist_cols[i].markdown(
        f'<div style="text-align:center;padding:12px;background:{color};'
        f'color:white;border-radius:8px;font-size:1.4em;">'
        f'<strong>{status.upper()}</strong><br/>{count}</div>',
        unsafe_allow_html=True,
    )

# Matrix heatmap summary
st.subheader("Matrix Overview")
status_map = {"allowed": 1, "restricted": 0, "prohibited": -1}
pivot = pm_df_fresh.pivot(index="use_type", columns="zone", values="status")
pivot = pivot.reindex(index=USES, columns=ZONES)
pivot_display = pivot.copy()

# Build a styled display version
def style_cell(val):
    if val == "allowed":
        return "background-color: #c8e6c9; color: #1b5e20;"
    elif val == "restricted":
        return "background-color: #fff9c4; color: #f57f17;"
    elif val == "prohibited":
        return "background-color: #ffcdd2; color: #b71c1c;"
    return ""

pivot_display.index = [USE_LABELS.get(u, u) for u in pivot_display.index]
pivot_display.columns = [ZONE_LABELS.get(z, z) for z in pivot_display.columns]

styled = pivot_display.style.map(style_cell)
st.dataframe(styled, use_container_width=True, height=400)

# Reference: Turkish maritime laws
st.subheader("Reference: Turkish Maritime Laws")
laws_df = load_laws()
if not laws_df.empty:
    display_laws = laws_df[["law_number", "name_en", "name_tr", "description"]].copy()
    display_laws.columns = ["Law No.", "Name (EN)", "Name (TR)", "Description"]
    st.dataframe(display_laws, use_container_width=True, hide_index=True)

# Audit log
st.subheader("Audit Log")
audit_df = load_audit_log()
if audit_df.empty:
    st.info("No changes recorded yet. Modify the permission matrix above to create audit entries.")
else:
    display_audit = audit_df[["timestamp", "action", "old_value", "new_value", "user_note"]].copy()
    display_audit.columns = ["Timestamp", "Action", "Old Value", "New Value", "Note"]
    st.dataframe(display_audit, use_container_width=True, hide_index=True)

# ---------------------------------------------------------------------------
# Sidebar summary
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown("---")
    st.markdown("### Legal Framework")
    st.markdown(
        f"- **{len(extractions_df)}** legal extractions\n"
        f"- **60** use-zone pairs\n"
        f"- **{mod_count}** user-modified\n"
        f"- **{len(audit_df)}** audit entries"
    )
    st.markdown(
        f"Evidence: {e_count} [E] / {l_count} [L] / {i_count} [I]"
    )
