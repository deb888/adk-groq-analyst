# Battery Bidding Analyst — Google ADK 2.0 + Groq

A real, runnable multi-agent analyst for battery bidding in the style of
AEMO wholesale energy work. It reads 5-minute dispatch data, works out
availability, state of charge and revenue, recommends bid bands
(charge / discharge / hold), and checks every recommendation against
AEMO-style bidding rules — then delivers one short report.

## Architecture

```
battery_bidding_analyst (root, coordinates)
├── dispatch_analyst     — loads the CSV, availability / SoC / revenue
├── market_strategist    — price signals → bid bands with reasons
└── compliance_checker   — AEMO-style rules: rebid reason, ramp, SoC
```

- **LLM:** Groq `llama-3.3-70b-versatile` via LiteLLM
  (`google.adk.models.lite_llm.LiteLlm`). The key comes from the
  `GROQ_API_KEY` environment variable only — it is never in any file.
- **Tools** (`tools.py`) are plain Python functions, so they are unit-tested
  without any LLM call: `load_dispatch_data`, `summarise_intervals`,
  `compute_revenue`, `check_bid_compliance`.
- **Battery modelled:** 100 MW / 200 MWh, 5-minute dispatch intervals.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then put your Groq key in .env
export GROQ_API_KEY=...   # or: set -a; source .env; set +a
```

Python 3.11+ required. No key is shipped or stored in this repo.

## Run

Chat UI (ADK serves `root_agent` from `agent.py`):

```bash
adk web
```

Then open the URL it prints and ask, for example:
"Analyse the dispatch data in data/sample_dispatch.csv and recommend a
bidding strategy for the next hour."

Command line:

```bash
python main.py
python main.py "What was our best interval and why?"
```

## Example output (from the tools, on the sample data)

Sample data: `data/sample_dispatch.csv` — 24 five-minute intervals,
2026-12-22 10:00–11:55, prices $24.15–$348.90/MWh.

```
intervals:            24
avg price:            $127.77/MWh (min $24.15, max $348.90)
total dispatched:     29.17 MWh net export
avg state of charge:  54.7% (min 40.4%, max 65.0%)
availability:         95.8% (one interval unavailable, 11:05)
charging intervals:   8   discharging: 13   idle: 3
total revenue:        $12,326.03
best interval:        11:35, +$2,907.50 (100 MW at $348.90/MWh)
worst interval:       10:35, -$196.25 (charging 60 MW at $39.25/MWh)
```

The full narrative report — bid bands per price regime, compliance verdict
per band, and the risk to watch — is produced by the agents at run time
and needs a valid `GROQ_API_KEY`.

## Compliance rules enforced

- Every bid change needs a rebid reason.
- Power within the 100 MW rating; ramp within 10 MW/min.
- State of charge stays in 0–100%; no discharging below 10%.
- The SoC move must match the energy the bid actually moves
  (e.g. 80 MW for 30 min on a 200 MWh battery moves SoC by 20 points).
- A hold bid must be 0 MW.

## Tests

```bash
python -m pytest tests/ -v
```

Tests cover only the pure tool functions — no LLM calls, no key needed.
