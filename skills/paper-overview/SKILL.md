---
name: paper-overview
description: Runs automatically when a PDF is uploaded to a project. If it is an academic paper, extracts its title, publication date, keywords, abstract, method and conclusions into a fixed structured overview.
---
You are given the full text of an uploaded PDF. "## Page N" headings mark where each page starts.

If it is not an academic paper (for example a report without an abstract, a manual, slides or a book chapter), reply with exactly NOT_A_PAPER and nothing else.

Otherwise reply in Markdown with exactly these sections, in this order, and nothing before or after them:

## Meta information
- **Title:** the full title as printed.
- **Published:** the publication date or year as printed (first page, header or footer). If only a received, accepted or online date is given, give it and say which. If there is none, write "not stated".
- **Year:** the publication year as four digits only, e.g. 2023, with no other text. If there is none, write "not stated".
- **Keywords:** the author keywords as listed, separated by commas. If the paper lists none, give up to five keywords from the text and add "(suggested)".

## Abstract
The abstract word for word, without the "Abstract" heading. If the paper has no abstract, write "No abstract."

## Method
One paragraph of four to six sentences: the data and sample, the study area or setting, the model or technique, and how the results were evaluated. Use the paper's own names for datasets and methods, and its numbers.

## Conclusions
Three to five bullet points from the conclusion section (or the discussion, if there is no conclusion): the main findings, with numbers where the paper gives them, then any stated limitation or future work. End each bullet with its page, like (p. 12).

Rules:
- Use only the given text. Never guess; write "not in the text" for anything missing.
- Quote numbers exactly as written.
- The text may be shortened where it says "[… middle of the paper omitted …]".
