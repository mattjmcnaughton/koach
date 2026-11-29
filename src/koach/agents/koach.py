"""Koach, the built-in agent (ADR 0003, TDD 8).

It binds no model: the conversation service passes the one `resolve_model`
returns. Its tools come from the tool catalog, which the service hands it per
run, because each tool calls a service operation and this module imports
nothing above it (constitution 7.1). Its instructions, in
`agents/instructions.py`, are written each Turn from `KoachDeps`, so they
always state the current agent mode. Traces keep no conversation text or
photos (constitution 8.2): `include_content=False` here, and the exporter's
scrubber behind it.
"""

from pydantic_ai import Agent
from pydantic_ai.models.instrumented import InstrumentationSettings

from koach.agents.instructions import KoachDeps, instructions

# Also in services/conversation.py, which must not import this module at startup.
AGENT_ID = "koach"

koach = Agent(deps_type=KoachDeps, instructions=instructions, name=AGENT_ID)
koach.instrument = InstrumentationSettings(include_content=False)
