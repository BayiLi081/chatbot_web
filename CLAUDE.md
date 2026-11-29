# Claude project rules for PAI

Read and follow [AI_DATA_POLICY.md](AI_DATA_POLICY.md) before changing data handling or AI features. It is the single source of truth for which application data may be sent to AI.

Daystreak records are strictly local-only and stored separately. Never include them in prompts, embeddings, weekly To-do briefings, calendar events, AI tools, or project graphs. Preserve weekly summary caching, with an exception only for an explicit **Regenerate summary** action, and preserve explicit model-payload allowlists. Run the boundary tests when modifying these features.

Keep this file and `CODEX.md` pointing to the same policy instead of maintaining separate, conflicting rules.

Library collections, tags and item details are local-only organization metadata in `DATA_DIR/library.json`; follow [AI_DATA_POLICY.md](AI_DATA_POLICY.md) and never include this metadata in model, embedding or graph inputs.

Chats explicitly started through Writing library use the saved writing-style profile on every reply, as defined in [AI_DATA_POLICY.md](AI_DATA_POLICY.md); never send raw samples for this chat mode.

Notes project files and their metadata are local-only except as [AI_DATA_POLICY.md](AI_DATA_POLICY.md) allows: in a chat started by Notes Ask, the model may read, through `read_cited_file`, only files that its attached notes link to, one requested file at a time, and never from a locked project. Never embed, graph or automatically attach these files.

Library PDF metadata extraction follows [AI_DATA_POLICY.md](AI_DATA_POLICY.md): only the selected PDF’s bounded opening-page text may reach the model through Add PDF’s visible, default-on AI option or Fill missing metadata with AI. Never send existing Library metadata, collections, tags, notes or unrelated stores. Preserve manual fields; validate source evidence. Never embed or graph these uploads automatically. Explicit project/hub Add from Library imports only the selected original PDF through normal document processing; collection names, tags and item details must never enter that model input.
