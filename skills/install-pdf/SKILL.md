---
description: Install the light PDF parser (pdftext + pdfplumber, ~60 MB) into an isolated venv. Covers most PDFs with fast, accurate text extraction; ruled tables are read row by row. For complex layouts (figures, scanned docs), use /rtfm:install-pdf-full instead.
---

Install RTFM's light PDF parser by running this command via the Bash tool:

```bash
"${CLAUDE_PLUGIN_ROOT}/bin/rtfm-install-extras" pdf
```

After it completes, tell the user to restart Claude Code so the MCP server picks up the new extras venv, then run `rtfm_sync` (or wait for the next UserPromptSubmit hook) to actually index any PDFs in the project.

If the user has complex PDFs (figures, tables without rules, scanned layouts), suggest `/rtfm:install-pdf-full` instead — that one pulls marker-pdf with a CPU-only torch build (~1.5 GB).
