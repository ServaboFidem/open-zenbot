---
name: Obsidian Smart Tagger
slug: obsidian-smart-tagger
use: Audit existing vault tags and apply consistent YAML frontmatter tags to one or more Obsidian notes without inventing redundant tag synonyms.
access:
  - shell
---
Adapted from `tpitsunov/obsidian-skills` (`smart_tagger`).

## Workflow
1. Inspect the vault's existing tag taxonomy with `obsidian tags counts sort=count` so you reuse established tags instead of creating duplicates.
2. Read the target note(s) and pick 2–5 specific, consistent tags that match the vault's naming style (lowercase kebab-case or nested `parent/child` as already used in the vault).
3. Update the note's YAML `tags` property (`obsidian property:set` or clean frontmatter edit) without `#` prefixes inside YAML, and summarize the tags added.
