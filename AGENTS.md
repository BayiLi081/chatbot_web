# PAI project instructions

Follow [CODEX.md](CODEX.md) and the shared [AI_DATA_POLICY.md](AI_DATA_POLICY.md) when working on this application. In particular, Daystreak data is local-only and must never enter any model prompt, embedding, or graph pipeline. `CLAUDE.md` references the same policy; keep these entry points consistent.

Library collections, tags and item details are local-only organization metadata in `DATA_DIR/library.json`; follow [AI_DATA_POLICY.md](AI_DATA_POLICY.md) and never include this metadata in model, embedding or graph inputs.

Chats explicitly started through Writing library use the saved writing-style profile on every reply, as defined in [AI_DATA_POLICY.md](AI_DATA_POLICY.md); never send raw samples for this chat mode.

Notes project files and their metadata are local-only except as [AI_DATA_POLICY.md](AI_DATA_POLICY.md) allows: in a chat started by Notes Ask, the model may read, through `read_cited_file`, only files that its attached notes link to, one requested file at a time, and never from a locked project. Never embed, graph or automatically attach these files.

Library PDF metadata extraction follows [AI_DATA_POLICY.md](AI_DATA_POLICY.md): only the selected PDF’s bounded opening-page text may reach the model through Add PDF’s visible, default-on AI option or Fill missing metadata with AI. Never send existing Library metadata, collections, tags, notes or unrelated stores. Preserve manual fields; validate source evidence. Never embed or graph these uploads automatically. Explicit project/hub Add from Library imports only the selected original PDF through normal document processing; collection names, tags and item details must never enter that model input.
