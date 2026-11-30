---
inclusion: always
---
# How we build today (scaffold mode)

Before the event the team prepared the scaffold: config, data models, SQLite storage, the LLM client and router,
the OpenStreetMap client and geometry helpers, calendar sinks, the FastAPI routes, the web app, static reference
data and the full test suite (pre-built code and specs are allowed by the rules). It is copied in one commit (S01).

Today we write the AI logic with Kiro from the spec in `.kiro/specs/ai-pipeline/` (requirements.md, design.md,
tasks.md): text cleaning and guard, classify/extract prompts, the map-grounding agent, code-decided matching,
the personalised plan with coverage repair, calendar banners, the orchestrator and the live feed sync.

Rules for every task:
1. Implement one task from tasks.md per chat. Write the code yourself from the requirements and design; the
   design's interface section gives the exact names and signatures the scaffold and tests call.
2. Do not modify scaffold files or tests. If a test or scaffold file seems wrong, explain why instead of changing it.
3. Run the task's tests (and live check when listed) and fix until they pass.
4. Never run git commit or git push — the human commits after reviewing.
5. Never put API keys or tokens in any file except `.env`.
6. Extended-requirement work comes after the core tasks, as new tasks appended to tasks.md.
