"""CLI runner: ask the battery bidding analyst a question, print the report.

Usage:
    export GROQ_API_KEY=...
    python main.py ["your question"]
"""

import asyncio
import os
import sys

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from agent import root_agent

APP_NAME = "battery_bidding_analyst"
USER_ID = "cli-user"
DEFAULT_QUESTION = (
    "Analyse the dispatch data in data/sample_dispatch.csv for the last "
    "2 hours and recommend a bidding strategy for the next hour."
)


async def ask(question: str) -> str:
    session_service = InMemorySessionService()
    runner = Runner(agent=root_agent, app_name=APP_NAME, session_service=session_service)
    session = await session_service.create_session(app_name=APP_NAME, user_id=USER_ID)
    async for event in runner.run_async(
        user_id=USER_ID,
        session_id=session.id,
        new_message=types.Content(role="user", parts=[types.Part(text=question)]),
    ):
        if event.is_final_response() and event.content and event.content.parts:
            return event.content.parts[0].text or ""
    return "No final response received."


def main() -> None:
    if not os.environ.get("GROQ_API_KEY"):
        print("GROQ_API_KEY is not set. Export it first: export GROQ_API_KEY=...")
        sys.exit(1)
    question = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_QUESTION
    print(asyncio.run(ask(question)))


if __name__ == "__main__":
    main()
