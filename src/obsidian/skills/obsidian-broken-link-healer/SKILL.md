---
name: Obsidian Broken Link Healer
slug: obsidian-broken-link-healer
use: Find unresolved or broken wikilinks in an Obsidian vault and repair typos, moved notes, or alias mismatches safely.
access:
  - shell
---
Adapted from `tpitsunov/obsidian-skills` (`broken_link_healer`).

## Workflow
1. Run `obsidian unresolved verbose` to list unresolved `[[wikilinks]]` and the notes containing them.
2. Compare each broken link against existing vault files (`obsidian files`) and aliases to distinguish typos/renames from intentionally uncreated placeholder notes.
3. Present a clear table of proposed fixes (`source note`, `broken link`, `suggested target`, `confidence`) and wait for confirmation before editing multiple files.
4. Leave intentional future-note links untouched unless the user asks to create stub notes for them.
