# Codex primary agent runtime

Catalyst keeps one stable chat, tool, workspace, session, SSE, and UI contract.
`CATALYST_AGENT_CORE` selects only the provider adapter:

| Value | Behavior |
|---|---|
| `auto` (default) | Codex, then Antigravity, then the existing Gemini/local fallbacks |
| `codex` | Codex, then the existing generic Gemini/local recovery path |
| `antigravity` / `agy` | Existing Antigravity adapter, then existing recovery path |
| `llm` | Existing Gemini tool loop and local recovery path |

## Server setup

1. Install Node 18+ and the Codex runtime dependencies:

   ```bash
   cd code/backend/codex-service
   npm install --omit=dev
   ```

2. In the server-only `.env`, add:

   ```dotenv
   CATALYST_AGENT_CORE=auto
   OPENAI_API_KEY=your_openai_api_key
   # Optional override; default is gpt-5.4-mini
   # CATALYST_CODEX_MODEL=gpt-5.4-mini
   # Optional: CATALYST_CODEX_EFFORT=medium
   ```

   `CATALYST_CODEX_API_KEY` is supported as an explicit alternative. Never put
   either key in `runtime-config.json`, frontend variables, Git, or browser code.

3. Keep existing `GEMINI_API_KEY`, AGY configuration, and Gemini Live settings.
   They are used unchanged by Antigravity, Gemini fallback, and voice.

## Operational behavior

Codex runs in a read-only workspace sandbox. Catalyst's existing tool executor
continues to own materials facts, project writes, model-service calls, UI actions,
session traces, and workspace updates. A Codex error, timeout, empty response, or
unavailable runtime returns control to the Antigravity adapter in `auto` mode.

## Smoke checks

```bash
python -m pytest -q code/backend/tests/test_agent_provider_routing.py
python -m pytest -q code/backend/tests
npm run build --prefix code/frontend
```

After the backend is running, open the UI and verify: open material identity,
grounded property lookup, neighborhood UI action, an Antigravity-only turn, and
Gemini Live voice with `GEMINI_API_KEY`.
