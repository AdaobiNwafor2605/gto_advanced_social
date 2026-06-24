# Simulated Client Guide — DemoCo dry-run

Run the playbook on synthetic data before onboarding a real client. The engine (`src/`) is client-agnostic; all client-specific settings live in **`clients/<name>.py`**.

---

## Architecture (what changed)

| Layer | Role |
|-------|------|
| `src/config.py` | Generic `ClientConfig` only — column names, lags, events list, SD params |
| `src/events.py` | General `KnownEvent` types (pause, regime, etc.) |
| `clients/subway.py` | Subway profile (production) |
| `clients/simulated.py` | Simulated profile + events + V0 floor |
| Playbook Section 1 | `CLIENT = "simulated"` → loads the profile |

No `if/else` for data paths. One line switches the whole run.

---

## What you need (checklist)

| Item | Simulated (DemoCo) | Where |
|------|-------------------|--------|
| **Daily CSV** | `data/simulated_demo_client.csv` | Generator script |
| **Client profile** | `clients/simulated.py` | Columns, events, lags, floor, cutoffs |
| **Playbook switch** | `CLIENT = "simulated"` | Section 1 |

Everything else (models, gate, allocation, guarantee) runs from the packaged `src/` engine unchanged.

### Embedded events

| Event | Dates | Platforms | Effect |
|-------|-------|-----------|--------|
| Hard-stop pause | 2025-08-05 → 2025-08-20 | Alpha, Beta | `EXCLUDE` |
| Regime boundary | from 2026-01-01 | Alpha | `REGIME` feature |
| Late start | from 2026-01-15 | Gamma | Thin platform path |

---

## Step-by-step

### 1. Generate data

```bash
python3 scripts/generate_simulated_client_data.py
```

### 2. Calibrate V0 floor (only if you change seed or generator)

```bash
python3 scripts/calibrate_v0_floor.py --client simulated
```

Paste output into `v0_floor` in `clients/simulated.py`.

### 3. Run the playbook

Open `notebooks/guaranteed_outcomes_playbook_v0.1.ipynb`.

In **Section 1**, set:

```python
CLIENT = "simulated"
```

Run all cells top-to-bottom.

### 4. Switch back to Subway

```python
CLIENT = "subway"
```

---

## Onboarding a new real client

1. Copy `clients/simulated.py` → `clients/your_client.py`
2. Edit the `profile` object:
   - `config` — `ClientConfig(...)` with your column names, `events=[KnownEvent.pause(...), ...]`, lags
   - `data_path` — path relative to `notebooks/` folder
   - `v0_floor`, `cv_cutoffs`, `budget`, `days`, `attribution_windows`
3. Set `CLIENT = "your_client"` in the playbook
4. Run `python3 scripts/calibrate_v0_floor.py --client your_client` to measure V0 floor

**Sync rule:** if you edit the data generator, update event dates in the matching client profile too.

---

## File map

| File | Purpose |
|------|---------|
| `clients/simulated.py` | Simulated client profile |
| `clients/subway.py` | Subway client profile |
| `data/simulated_demo_client.csv` | Generated data |
| `scripts/generate_simulated_client_data.py` | Create synthetic CSV |
| `scripts/calibrate_v0_floor.py` | Measure `v0_floor` for any client |
