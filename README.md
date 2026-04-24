# Nodepipe MVP

Nodepipe is a small PySide6 desktop prototype for drawing a directed, tree-shaped water network and calculating edge flows.

The solver is intentionally simple: each open edge flow is the sum of the node demands downstream of that edge. Closed edges get zero flow and mark downstream nodes as unserved. If the source has `source_head_m`, the app also estimates node heads with the simplified formula in `engine/hydraulics.py`.

## Requirements

- Python 3.11+
- `PySide6`, `numpy`, `pytest`

Install dependencies:

```bash
pip install -r requirements.txt
```

Run the app:

```bash
python -m app.main
```

Run tests:

```bash
pytest -q
```

## Features

- Interactive `QGraphicsScene` canvas for directed nodes and edges.
- Drag-and-drop node positioning with automatic edge updates.
- Side panel for editing selected node and edge properties.
- Toolbar actions: `New`, `Open`, `Save`, `Calculate`, `Select`, `Add Node`, `Add Edge`, `Delete`.
- JSON project load/save.
- Validation for unique IDs, valid references, exactly one source, no cycles, source reachability, and positive edge geometry.
- Results table and edge labels showing calculated flows.

## Data Format

Projects are saved as JSON:

```json
{
  "nodes": [
    {
      "id": "S",
      "name": "Source",
      "x": 0.0,
      "y": 0.0,
      "demand_Lps": 0.0,
      "is_source": true,
      "source_head_m": 120.0
    },
    {
      "id": "N1",
      "name": "Node 1",
      "x": 120.0,
      "y": 60.0,
      "demand_Lps": 2.5,
      "is_source": false,
      "source_head_m": null
    }
  ],
  "edges": [
    {
      "id": "E1",
      "from_id": "S",
      "to_id": "N1",
      "length_m": 100.0,
      "diameter_mm": 110.0,
      "status": "open"
    }
  ]
}
```

## Project Layout

```text
app/        PySide6 UI and canvas
engine/     Network model, validation, flow solver, simplified head calculation
io/         JSON load/save helpers
tests/      Solver tests
```

## Current Limits

- Only directed tree networks are supported.
- Looped or meshed networks are rejected.
- There is no full hydraulic simulation: no pressure-driven demand, pumps, reservoirs, controls, transients, or iterative network balancing.
- Persistence is JSON files only; there is no database, API, or background service.
