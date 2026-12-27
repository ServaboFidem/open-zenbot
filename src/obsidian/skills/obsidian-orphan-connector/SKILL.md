---
name: Obsidian Orphan Connector
slug: obsidian-orphan-connector
use: Find disconnected orphan notes in an Obsidian vault and suggest or add meaningful wikilink connections to related notes.
access:
  - shell
---
Adapted from `tpitsunov/obsidian-skills` (`orphan_connector`).

## Workflow
1. List orphan notes with `obsidian orphans` (or target a specific note the user names).
2. Read each orphan note's content and search the vault (`obsidian search:context`) for related concepts, projects, or MOCs.
3. Propose specific bidirectional links (`[[Target Note]]` + a short reason why they connect), prioritizing existing MOCs and closely related notes over weak keyword matches.
4. Apply link additions only after the user confirms (or directly if the user asked you to connect a specific note).
