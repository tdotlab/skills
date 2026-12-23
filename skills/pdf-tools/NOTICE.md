# Where this came from

The script and the wording are new. No code or text was copied from another skill. These skills were tested first, and each gave an idea:

- **Anthropic's `pdf`** (github.com/anthropics/skills, Apache-2.0): treat real fields and printed forms as two different jobs, and find the printed lines and boxes from the page's own drawing.
- **Hermes's `pdf`** by Nous Research (github.com/NousResearch/hermes-agent, MIT): look at the file first and flag scanned pages, and give commands instead of code to copy.
- **OpenAI's `pdf`** (github.com/openai/skills, Apache-2.0): turn the result into pictures and look at it before handing it over.
- **MiniMax's `minimax-pdf`** (github.com/MiniMax-AI/skills, MIT): write the content first and let a script do the layout.

## What it uses

`setup` downloads these from the Python package index. They aren't part of this folder.

- PyMuPDF, under AGPL-3.0 or a paid license from Artifex. Using it to work on your own files is free. If you build it into a product that you give or offer to others, read its license first.
- ReportLab, BSD license.
- Tesseract, Apache-2.0, installed separately and only needed for scans.
