---
name: Obsidian MOC Builder
slug: obsidian-moc-builder
use: Organize a topic, folder, or set of related Obsidian notes into a structured semantic Map of Content (index note).
access:
  - shell
---
Adapted from `tpitsunov/obsidian-skills` (`moc_builder`).

## Workflow
1. Gather candidate notes for the requested topic or folder using `obsidian search`, `obsidian files folder="..."`, or `obsidian tag name="..."`.
2. Read titles, frontmatter summaries, and headings to group notes **by meaning and workflow stage**, not just alphabetically.
3. Draft a Map of Content note using `[[wikilinks]]` grouped under concise headings, with a 1-line description for each linked note and a brief "Gaps / Open questions" section if obvious topics are missing.
4. Confirm the target filename/folder with the user (or place drafts in an inbox/outbox folder if the user prefers) before overwriting an existing MOC.
