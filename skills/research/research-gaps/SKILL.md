---
name: research-gaps
description: Find research gaps across the papers of a learning hub or project, from the limitations and future work their authors state and from what the collection leaves out.
triggers: In a project or hub chat - what are the gaps; what is missing; what should I study next; future work; 研究空白; 研究缺口; 未来研究方向
---
First call paper_overviews to read every paper in the collection. The evidence passages were retrieved for the question's wording, so they rarely hold limitations: drop the ones that don't help when you first call search_passages.

Before writing, check the gaps you plan to report against the papers themselves: for each stated gap, call search_passages with `paper` set to the overview heading and `page` to the page its bullet cites, and drop passages that turn out useless as you go. Read only the pages behind the gaps you will report, not every bullet.

Work from evidence in this order:
1. **Stated by the authors:** each paper's "Limitations stated by the authors" and "Future work proposed by the authors". Group points that several papers make; a gap that several papers state outranks one that only one paper states.
2. **Inferred from the collection:** something clearly absent across the papers' methods, data, settings, research designs, contribution types or conclusions, e.g. every study uses data from one country, or none is an experiment. Use this only to add to the stated gaps, never instead of them.

Reply in Markdown with exactly these sections, in this order:

## Coverage
A table with one row per sub-theme (or per group of similar papers you form, if there are no sub-themes): papers (count), years, data and settings, main methods, research designs and contribution types (from each paper's tags).

## Gaps
Three to six gaps, stated ones first, then by how many papers support them. For each:
- **Gap:** one sentence naming what is missing.
- **Basis:** "Stated by N papers" or "Inferred from the collection".
- **Evidence:** for a stated gap, each author's point in a few words, cited by passage number like [12] once you have read its page, otherwise as (heading, p. N); for an inferred gap, what the papers do instead, with citations, and what none of them does.
- **Next study:** one sentence on a study that would close it.

## Caveats
What this collection cannot show, e.g. that a gap may already be filled by papers outside it. List papers whose limitations or future work were "not extracted" (their overviews are older) or "none stated", since they could not contribute stated gaps.

Rules:
- A stated gap must quote or closely paraphrase a limitation or future-work bullet, with its citation. If you cannot point to the bullet, it is not stated; label it inferred or leave it out.
- If the page a bullet cites does not say what the bullet claims, trust the page: correct the gap or leave it out.
- Never present general knowledge or your own critique of a paper as a finding of these papers.
- Absence here is not absence in the literature: write "in this collection", never "no studies have".
- Cite only papers in the overviews or passages. Never invent a paper, page or number.
