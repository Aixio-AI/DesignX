---
name: clone
description: Use for dx clone or a request to initialize a local workspace from the official DesignX catalog and search index or restore the three author records from a personal Dataset.
---

# dx clone

Run `./dx clone` from the DesignX checkout. It downloads `catalog.json` and `search-index.sqlite3` from one commit on `xiabs/DesignX`’s `main` into the checkout root and initializes an empty local `operations.json` based on that commit. For a personal Dataset, it copies all three author records from the selected revision. A public source supports anonymous downloads. Images, previews, and template bundles stay on the Hub.

Use `--directory` for a different local destination. Use `--source` for a different Dataset ID or a Hub Dataset tree URL that selects a revision or subfolder.

```bash
./dx clone
./dx clone --directory "./workspace" --source "account/dataset"
```

The command validates the catalog and search index together and records the pinned revision in `.designx/catalog-source.json`. It preserves an existing local author log and stops when replacing a different catalog, index or source would be necessary. Report the destination and source revision from the result.
