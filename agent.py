"""Battery bidding analyst: a multi-agent app on Google ADK 2.0 + Groq.

Root agent `battery_bidding_analyst` coordinates three sub-agents:
- dispatch_analyst: reads dispatch data, availability, SoC, revenue.
- market_strategist: reads price signals, recommends bid bands.
- compliance_checker: checks the recommendation against AEMO-style rules.

The LLM is Groq's llama-3.3-70b-versatile via LiteLLM. The API key comes
from the GROQ_API_KEY environment variable only — never hardcoded.
`adk web` in this directory serves this app using `root_agent` below.
"""

from google.adk.agents import Agent
from google.adk.models.lite_llm import LiteLlm

from tools import (
    check_bid_compliance,
    compute_revenue,
    load_dispatch_data,
    summarise_intervals,
)

MODEL = "groq/llama-3.3-70b-versatile"


def _model() -> LiteLlm:
    return LiteLlm(model=MODEL)


dispatch_analyst = Agent(
    name="dispatch_analyst",
    model=_model(),
    description="Analyses battery dispatch intervals: availability, state of charge and revenue.",
    instruction=(
        "You analyse battery dispatch data. Use load_dispatch_data to read "
        "data/sample_dispatch.csv, then summarise_intervals and compute_revenue. "
        "Report: availability %, average/min/max state of charge, total energy "
        "dispatched (MWh), and total revenue with the best and worst intervals. "
        "State only what the data shows."
    ),
    tools=[load_dispatch_data, summarise_intervals, compute_revenue],
)

market_strategist = Agent(
    name="market_strategist",
    model=_model(),
    description="Recommends bid bands (charge / discharge / hold) from price signals.",
    instruction=(
        "You recommend a bidding strategy from price signals. Use "
        "load_dispatch_data and summarise_intervals on data/sample_dispatch.csv. "
        "Recommend one bid band per price regime: charge when prices are low, "
        "discharge when prices are high, hold when prices are flat. For each band "
        "give the MW, the expected state-of-charge move, and a one-line reason. "
        "Never recommend discharging below 10% state of charge or charging above "
        "100%. Keep MW within the 100 MW battery rating."
    ),
    tools=[load_dispatch_data, summarise_intervals],
)

compliance_checker = Agent(
    name="compliance_checker",
    model=_model(),
    description="Checks bid recommendations against AEMO-style bidding rules.",
    instruction=(
        "You check bid recommendations against AEMO-style bidding rules. For every "
        "bid band the strategist proposes, call check_bid_compliance with the "
        "action, MW, duration, start/end state of charge, ramp rate and reason. "
        "Report each band as compliant or not, list every violation in plain "
        "language, and give a one-line fix for each violation."
    ),
    tools=[check_bid_compliance],
)

root_agent = Agent(
    name="battery_bidding_analyst",
    model=_model(),
    description="Coordinates the battery bidding analysis and delivers the final recommendation.",
    instruction=(
        "You coordinate the battery bidding analysis. First ask dispatch_analyst "
        "for the dispatch summary and revenue. Then ask market_strategist for bid "
        "bands. Then ask compliance_checker to verify every band. Finally deliver "
        "a short report: dispatch summary, recommended bid bands with reasons, "
        "compliance verdict, and one risk to watch. If any band fails compliance, "
        "say so plainly and give the corrected band."
    ),
    sub_agents=[dispatch_analyst, market_strategist, compliance_checker],
)
