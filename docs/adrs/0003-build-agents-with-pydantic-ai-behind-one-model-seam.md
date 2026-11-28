# Build agents with pydantic-ai behind one OpenRouter seam

**Status:** accepted (2026-10-23) · **Agreed with:** project owner
**Applies to:** R0 onward · **Constitution:** 3.3, 4.3, 4.4, 7.1, 8.2 · **PRD:** AGT-1 to AGT-11, AGT-6, PRIV-4

The built-in agent records entries from a sentence or a photo, asks clarifying questions,
and later makes offers and runs the daily review. Its model must be swappable
without touching agent code. The default test suite must never call a paid model.

Agents are built with pydantic-ai. An agent definition in `src/koach/agents/` declares
its instructions, its tools and its dependencies, and binds no model. One service,
`services/models.py`, resolves the model for each role from configuration. The model
must be on an allowlist, and is reached through OpenRouter. The value `stub` resolves
to a deterministic function model, used by tests and local development. Configuration
refuses `stub` when `ENV=production`.

Each agent tool calls exactly one service operation, the same one an API endpoint
calls (constitution 3.3). A tool never touches a repository or the database. An import
test, run in a fresh interpreter, fails the build if anything in `src/koach/agents/` or
`src/koach/domain/` imports a layer above it: services, repositories, models, `db`,
`config`, FastAPI, SQLAlchemy or a provider SDK (constitution 7.1).

Model calls are traced in Logfire without conversation text (constitution 8.2,
amended 2026-11-28): the agent instruments pydantic-ai with `include_content=False`,
and the trace exporter drops any prompt, reply, instruction or tool payload that
still arrives. A trace records only that a photo was sent.

**Considered options**
- *The OpenAI or Anthropic SDK directly:* rejected. Tool schemas, validation retries,
  streaming and the stub would all be built by hand.
- *A larger agent framework, such as LangChain or LangGraph:* rejected. It adds more
  surface than Koach's tool-calling loop needs (constitution 7.5).
- *Binding a model in each agent:* rejected. It breaks the single seam and makes tests
  depend on a provider.

**Consequences**
- Aleph's patterns carry over: `resolve_model`, the stub keyed on a stable hash of its
  input, sentinels in test input that force a failure or a clarifying question, and
  the subprocess layering test.
- Multi-turn agents use pydantic-ai `instructions`, not `system_prompt`, because the
  latter is dropped once history is present.
- Live-model tests are opt-in and marked `external`. Agent quality is not measured yet
  (NFR-2).
- R3's MCP tools and R4's daily review reuse the same agents, tools and seam.
