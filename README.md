# MSP Decision Support Tool

AI-driven decision support system for Marine Spatial Planning in Turkish coastal waters.

**Conference Paper:** 30th International Congress on Project Management and Engineering (AEIPRO 2026), Castellon, Spain.

**Authors:** Mateo-Fouz Varela, D.; Khan, A.H.; Carballo Sanchez, R.; Alvarez Fernandez, B.; Marey-Perez, M.

## Features

| Page | Description |
|------|-------------|
| **Dashboard** | Key metrics, study area map, 6-step workflow overview |
| **NLP Explorer** | Browse 2,331 extractions across 18 categories from 286 documents |
| **Legal Framework** | Human-in-the-loop permission matrix editor (6 zones x 10 uses) with audit trail |
| **Complexity Map** | Interactive maps of 5 coastal complexity indices + overall score |
| **Opportunity Zones** | Suitability screening for 5 new marine uses (706 cells, 17,650 km2) |
| **Audit Trail** | Cell-level traceability of the full decision chain |

## Run Locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

The SQLite database (`database/msp_tool.db`) is pre-built and included in the repository.

## Data Sources

- **NLP Corpus:** 248 Q1 research papers + 38 Turkish legal texts
- **Geospatial Grid:** 13,583 cells (5 km x 5 km) covering Turkish coastal waters
- **Complexity Indices:** Use intensity, conflict potential, ecological sensitivity, socioeconomic pressure, legal constraint
- **Clustering:** DBSCAN (3 coastal typologies + noise)

## Technology Stack

- [Streamlit](https://streamlit.io/) — UI framework
- [Pydeck](https://pydeck.gl/) — Geospatial visualisation
- [Altair](https://altair-viz.github.io/) — Interactive charts
- SQLite — Embedded database
- Pandas / NumPy — Data processing
