# Claude project rules for PAI

Read and follow [AI_DATA_POLICY.md](AI_DATA_POLICY.md) before changing data handling or AI features. It is the single source of truth for which application data may be sent to AI.

Daystreak records are strictly local-only and stored separately. Never include them in prompts, embeddings, weekly To-do briefings, calendar events, AI tools, or project graphs. Preserve weekly summary caching, with an exception only for an explicit **Regenerate summary** action, and preserve explicit model-payload allowlists. Run the boundary tests when modifying these features.

Keep this file and `CODEX.md` pointing to the same policy instead of maintaining separate, conflicting rules.
