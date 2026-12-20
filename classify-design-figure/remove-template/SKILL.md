---
name: remove-template
description: Remove one template by its exact tpl- ID from a local DesignX author library, or preview the removal. Use for requests such as “Remove template tpl-0123456789abcdef0123” or “delete this template from my library”. Update the catalog, SQLite index and operation log together. Keep local assets and remote datasets.
---

# Remove one local template

Use the user's [conversation language](../../skills/designx/SKILL.md#conversation-language) for every message, including questions, previews, errors and results.

Use this workflow when the user asks to remove a template or supplies the ID in response to a removal question. An ID in an example, lookup or design request does not authorize deletion.

1. Use one complete ID, `tpl-` followed by 20 lowercase hexadecimal characters. Ignore surrounding punctuation. If the target is missing or ambiguous, ask which ID to remove. Never substitute a search result, a list number or a partial match.
2. Use the author library the user specified, otherwise the root of the selected DesignX checkout that contains this Skill. Keep the user's platform and workspace. Do not initialize a library or switch to another one on failure.
3. From this Skill directory, run the checkout's Python interpreter with the arguments below. Replace `TEMPLATE_ID` and `LIBRARY` with the chosen values. For a preview only, append `--dry-run` and stop after reporting the result.

```bash
python scripts/remove_template.py TEMPLATE_ID --library "LIBRARY"
```

Report the result in the user's language. For `removed`, give the ID and previous path, and explain that the catalog and SQLite index were updated and one deletion was recorded in `operations.json`. The template files, cached bundles and remote datasets stay in place. For `dry-run`, report what would change. For `not-found`, report that the ID was absent and no deletion was logged. On error, share the reason and stop. Do not delete files by hand or publish changes.
