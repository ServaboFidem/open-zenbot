---
name: Obsidian Bases
slug: obsidian-bases
use: Create and edit Obsidian Bases (`.base` YAML files) with filters, formulas, and table/card views over vault notes.
---
Adapted from `obsidianmd/obsidian-skills` (MIT License, Steph Ango).

## `.base` file structure
A `.base` file is YAML with optional `filters`, `formulas`, `properties`, and `views`:
```yaml
filters:
  and:
    - file.inFolder("Projects")
    - status != "archived"
formulas:
  days_since_update: '(now() - file.mtime).days.round(0)'
views:
  - type: table
    name: Active Projects
    order:
      - file.name
      - status
      - formula.days_since_update
```
- Built-in file properties: `file.name`, `file.path`, `file.folder`, `file.tags`, `file.links`, `file.backlinks`, `file.ctime`, `file.mtime`.
- Supported view types: `table`, `cards`, `list`.
- Validate YAML syntax carefully and keep filter expressions readable.
