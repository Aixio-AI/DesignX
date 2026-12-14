# Sync a DesignX Dataset with Git

Use this workflow when the user asks to clone, pull, commit, or push a DesignX Dataset with Git. The GitHub checkout supplies the Skills and scripts. Run Dataset Git commands in a dedicated Hugging Face checkout whose `origin` is `https://huggingface.co/datasets/<account>/<dataset>` or the Hugging Face SSH equivalent. The GitHub checkout's ignore rules are for local data in the code repository. Preserve the Dataset's own `.gitignore` and `.gitattributes`. [Hugging Face Git repositories](https://huggingface.co/docs/hub/en/repositories-getting-started)

Use the confirmed author Dataset for author edits. Writing to `xiabs/DesignX` follows the maintainer's approved selection and merge workflow. [Author submission](../../commands/submit/SKILL.md) · [Official merge](../../commands/merge/SKILL.md#apply-an-authorized-merge)

## Clone or pull the Dataset

Use Git and Git LFS on the machine that runs these commands. Git Xet is an optional extension for Xet transfers. Use existing Hugging Face Git authentication for a private clone or a push. For HTTPS, the user can use a configured credential helper with Hugging Face CLI token login. For SSH, use the user's registered Hugging Face key. Keep credentials in the authentication tools and keep the remote URL free of tokens. [Xet and Git LFS](https://huggingface.co/docs/hub/en/xet/using-xet-storage) · [Hugging Face authentication](https://huggingface.co/docs/huggingface_hub/en/package_reference/authentication)

Replace `AUTHOR_ACCOUNT` with the confirmed owner of the existing author Dataset on `main`.

For the clone and pull processes only, pass `GIT_LFS_SKIP_SMUDGE=1` in the process environment to defer downloads. Preserve existing user settings. In a new terminal session use `set "GIT_LFS_SKIP_SMUDGE=1"` in Windows Command Prompt, `$env:GIT_LFS_SKIP_SMUDGE = "1"` in PowerShell, or `export GIT_LFS_SKIP_SMUDGE=1` in Bash or Zsh. Run the following Git commands individually, with the actual owner, Dataset name and branch.

```text
git clone --branch main "https://huggingface.co/datasets/AUTHOR_ACCOUNT/DesignX-dev" DesignX-dev-dataset
cd DesignX-dev-dataset
git lfs install --local
git remote get-url origin
```

Reuse the existing Hugging Face checkout when available. Confirm its remote and branch, and inspect `git status --short` before pulling. Preserve any pending changes and use a clean checkout for a new release when necessary.

Record the full SHA printed by the second command as the expected parent. Restore the previous environment before fetching individual LFS files.

```text
git pull --ff-only origin main
git rev-parse HEAD
```

```text
git lfs pull --include="catalog.json,search-index.sqlite3"
```

The skip-smudge option leaves large files as pointers. Materialize the matching catalog and index before reading or hashing them. Fetch only the bundles and previews needed for the task. Use `git lfs pull --include` with exact Dataset paths or `hf download` with the pinned revision. Fetch all remaining large files when the user explicitly wants a full local copy. [Download specific files](https://huggingface.co/docs/huggingface_hub/en/guides/download)

## Stage, commit, and push

1. Prepare the authorized edits from the recorded parent revision. For a personal submission, run the publication preparation against that SHA and copy the resulting package, including its prepared `operations.json`, into the target folder before `git add`. Stage the changed templates, previews, catalog, search and browse indexes, plus the author operation log for personal publication. For an official publication, record the verified commit in the private review store after the push. Validate bundles, match the search-index hash to the catalog, and check each new operation's timestamp. Keep caches, preferences, local credentials, and review staging files in the working environment. [Prepare the operation log for Git](../../commands/push/references/dataset-format.md#prepare-the-operation-log-for-git) · [Dataset file formats](file-formats.md)
2. Use `git add -- <approved paths>` when the checkout has unrelated files or edits. In a dedicated Dataset checkout containing only the verified release changes, `git add .` is appropriate. Review the staged paths and diff before making one commit. Preserve the repository's large-file attributes and use the installed LFS filters for binary files.
3. Fetch the destination branch and compare its current SHA with the expected parent before pushing. If the tip moved, examine the new catalog and log and prepare the approved changes again on the new parent. Use a normal fast-forward push so Git also rejects a concurrent incompatible update.

For a prepared, clean release checkout with only the approved files:

```text
git add .
git diff --cached --name-status
git diff --cached --check
git commit -m "Update DesignX template library"
git fetch origin main
git rev-parse FETCH_HEAD
```

Compare the returned SHA with the exact recorded parent. Only if they match, run the approved push.

```text
git push origin "HEAD:refs/heads/main"
```

If the comparison fails, stop and refresh the review. After a successful push, check that the destination branch contains the new commit and verify the changed files at that pinned revision on Hugging Face. For a submission, use the verified author revision in Discussions. Automated workflows can continue using `hf upload` or the Hub commit API. [Git and HTTP workflows](https://huggingface.co/docs/huggingface_hub/en/concepts/git_vs_http)
