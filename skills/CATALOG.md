# Skill catalog

Generated from the `name`, `description` and `triggers` lines at the top of each bundled `SKILL.md`: edit those, then run
`python chat.py catalog`. The chat model gets the same tables in its system prompt, plus any skills you install in the app
and minus the automatic ones, so it can choose skills without opening them.

### research

| Skill | Load it when | What it does |
|---|---|---|
| conflicting-findings | In a project or hub chat - do the papers agree; conflicting or contradictory results; consensus; why do findings differ; 结果矛盾; 研究共识; 結論是否一致 | Compare findings across the papers of a learning hub or project: where they agree, where they conflict, and what could explain the differences (data, setting, method, metric). |
| paper-overview | automatic | Runs automatically when a PDF is uploaded to a project. If it is an academic paper, extracts its title, publication date, keywords, contribution type, research design and article type tags, abstract, method, conclusions, and the limitations and future work its authors state into a fixed structured overview. |
| paper-summary | One paper pasted, attached or shown as a screenshot - summarise or explain this paper; make a research note; what does this paper find; 总结这篇论文; 论文笔记; 這篇論文講什麼 | Summarise an academic paper, abstract, or a screenshot of a paper page into a structured research note. |
| related-work-draft | In a project or hub chat - write the related work; draft a literature review; summarise the literature for my paper; 文献综述; 相关工作; 文獻回顧. Load write-in-my-style with it | Draft a related-work or literature-review section from the papers of a learning hub or project, organised by sub-theme, with a citation for every claim. |
| research-gaps | In a project or hub chat - what are the gaps; what is missing; what should I study next; future work; 研究空白; 研究缺口; 未来研究方向 | Find research gaps across the papers of a learning hub or project, from the limitations and future work their authors state and from what the collection leaves out. |

### writing

| Skill | Load it when | What it does |
|---|---|---|
| write-in-my-style | Any drafting, rewriting, extending or polishing of text for the user's paper, thesis, proposal, abstract or report; in my style; sound like me; 写论文; 帮我写; 润色; 改写; 寫論文. Load it together with any skill that does the task, e.g. related-work-draft | Write in the user's own voice, using the writing-style profile built from their Writing library. |
| writing-style-profile | automatic | Runs automatically when the user adds or removes samples in the Writing library. Reads their own past writing and describes their personal writing style as a profile that the write-in-my-style skill imitates. Not for chat requests. |
