# Sync a ModelScope DesignX Dataset with Git

Use a dedicated ModelScope Dataset checkout for requested Git operations. Verify that `origin` is `https://www.modelscope.cn/datasets/<account>/<dataset>.git` for the intended account and repository. Keep the DesignX code checkout separate. Preserve the Dataset's own `.gitignore` and `.gitattributes`.

Use the confirmed author Dataset for author edits. Writing to `AIXIO/DesignX-MS` follows the maintainer's approved selection and merge workflow. [Author submission](../../commands/submit/SKILL.md) · [Official merge](../../commands/merge/SKILL.md#apply-an-authorized-merge)

## Clone or pull the Dataset

Use Git and Git LFS on the machine running these commands. Check `git lfs version` before proceeding. For a private clone or push, use a ModelScope Git credential through the Git credential manager. A working SDK login alone does not establish a standalone Git session. Keep the remote URL free of tokens. For automated writes, use the [ModelScope command helpers](../../commands/SKILL.md#sign-in-to-modelscope) with the authenticated CLI session.

Set `AUTHOR_ACCOUNT` to the confirmed owner and use the actual Dataset name and branch. This example uses an existing personal `DesignX-dev` on `master`.

For the clone and pull processes only, pass `GIT_LFS_SKIP_SMUDGE=1` in the process environment to defer downloads. Preserve existing user settings. In a new terminal session use `set "GIT_LFS_SKIP_SMUDGE=1"` in Windows Command Prompt, `$env:GIT_LFS_SKIP_SMUDGE = "1"` in PowerShell, or `export GIT_LFS_SKIP_SMUDGE=1` in Bash or Zsh. Run the following Git commands individually, with the actual owner, Dataset name and branch.

```text
git clone --branch master "https://www.modelscope.cn/datasets/AUTHOR_ACCOUNT/DesignX-dev.git" DesignX-dev-dataset
cd DesignX-dev-dataset
git lfs install --local
git remote get-url origin
```

Reuse the existing ModelScope checkout when available. Confirm its remote and branch, and inspect `git status --short` before pulling. Preserve any pending changes and use a clean checkout for a new release when necessary.

Record the full SHA printed by the second command as the expected parent. Restore the previous environment before fetching individual LFS files.

```text
git pull --ff-only origin master
git rev-parse HEAD
```

```text
git lfs pull --include="catalog.json,search-index.sqlite3"
```

The skip-smudge option leaves large files as pointers. Materialize the matching catalog and index before reading or hashing them. Fetch the bundles and previews needed for the task with `git lfs pull --include` and exact Dataset paths, or use the [pinned download helper](protocol.md#template-access). Fetch all remaining large files when the user explicitly wants a full local copy.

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
git fetch origin master
git rev-parse FETCH_HEAD
```

Compare the returned SHA with the exact recorded parent. Only if they match, run the approved push.

```text
git push origin "HEAD:refs/heads/master"
```

If the comparison fails, stop and refresh the review. After a successful push, verify that the destination branch contains the new commit and compare the changed files at that exact SHA. Use the verified author revision when [opening an issue](../../commands/submit/SKILL.md#submit-the-verified-revision).
