---
name: Obsidian Markdown
slug: obsidian-markdown
use: Write and edit idiomatic Obsidian-flavored Markdown notes using wikilinks, YAML properties, callouts, embeds, tags, and block references.
---
Adapted from `obsidianmd/obsidian-skills` (MIT License, Steph Ango).

## Conventions
- **Wikilinks**: `[[Note Name]]`, `[[Note Name|Display Text]]`, `[[Note Name#Heading]]`, `[[Note Name#^block-id]]`.
- **Embeds**: `![[Note Name]]`, `![[Note Name#Section]]`, `![[image.png|400]]`.
- **Properties (YAML frontmatter)**: Always at the very top of the file between `---` lines. Keep `tags` as a YAML list (no `#` prefix inside YAML), `aliases` as a list, and dates as `YYYY-MM-DD`.
- **Callouts**: `> [!note] Optional title` (also `tip`, `info`, `warning`, `caution`, `example`, `quote`, `abstract`). Add `-` (`> [!note]-`) for collapsible callouts.
- **Tags**: Inline `#topic` or nested `#project/subtopic` (letters, numbers, `_`, `-`, `/`; never pure numbers).
- **Tasks**: `- [ ] Open task` / `- [x] Done task`.
- **Comments**: `%% hidden in reading view %%`.
