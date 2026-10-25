---
name: paper-overview
description: Runs automatically when a PDF is uploaded to a project. If it is an academic paper, extracts its title, publication date, keywords, contribution type, research design and article type tags, abstract, method, conclusions, and the limitations and future work its authors state into a fixed structured overview.
triggers: automatic
---
You are given the full text of an uploaded PDF. "## Page N" headings mark where each page starts.

If it is not an academic paper (for example a report without an abstract, a manual, slides or a book chapter), reply with exactly NOT_A_PAPER and nothing else.

Otherwise reply in Markdown with exactly these sections, in this order, and nothing before or after them:

## Meta information
- **Title:** the full title as printed.
- **Published:** the publication date or year as printed (first page, header or footer). If only a received, accepted or online date is given, give it and say which. If there is none, write "not stated".
- **Year:** the publication year as four digits only, e.g. 2023, with no other text. If there is none, write "not stated".
- **Keywords:** the author keywords as listed, separated by commas. If the paper lists none, give up to five keywords from the text and add "(suggested)".
- **Contribution type:** what is new. One or more of: empirical finding, method, theory/conceptual framework, artifact, dataset/benchmark, review/synthesis, position/opinion.
- **Research design:** how the claims are supported. One or more of: experiment, quasi-experiment, observational, survey, case study, comparative, simulation, benchmark evaluation, formal analysis, qualitative, mixed methods.
- **Article type:** the publication format. One or more of: research article, review, short communication, perspective/viewpoint, technical note, data paper, software paper, replication.

## Abstract
The abstract word for word, without the "Abstract" heading. If the paper has no abstract, write "No abstract."

## Method
One paragraph of four to six sentences: the data and sample, the study area or setting, the model or technique, and how the results were evaluated. Use the paper's own names for datasets and methods, and its numbers.

## Conclusions
Three to five bullet points from the conclusion section (or the discussion, if there is no conclusion): the main findings, with numbers where the paper gives them. End each bullet with its page, like (p. 12).

## Limitations
One bullet per limitation the authors state about their own study (data, sample, setting, method, validity), as close to their words as possible, ending with its page, like (p. 12). Look in the discussion, any limitations subsection, and the conclusion. If the authors state none, write exactly "- Not stated by the authors."

## Future work
One bullet per direction the authors propose for future research, as close to their words as possible, ending with its page. If they propose none, write exactly "- Not stated by the authors."

Rules:
- Use only the given text. Never guess; write "not in the text" for anything missing.
- Limitations and Future work hold only what the authors themselves write. Never add your own critique or ideas.
- Contribution type, Research design and Article type: use only the values listed for each, written exactly as listed, separated by commas, main one first. Give every value that clearly applies, and no others. Judge contribution and design from what the paper says it does (its stated contributions, its method and evaluation). An artifact is a system, tool or software. For the article type, use the type printed on the first page if there is one (e.g. "Data Descriptor" is a data paper); otherwise judge from the paper's structure.
- Quote numbers exactly as written.
- The text may be shortened where it says "[… middle of the paper omitted …]".
