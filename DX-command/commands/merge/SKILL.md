---
name: merge
description: Use for the DesignX maintainer's dx merge command in chat to apply approved templates from a xiabs/DesignX Discussion to the official Dataset.
---

# dx merge

Use the Discussion URL or number supplied by the maintainer, or the Discussion already under review in this conversation. For example, `dx merge Discussion #12` targets Discussion 12 on `xiabs/DesignX`. If the target is unclear, ask which Discussion to merge.

1. Follow [the maintainer review workflow](../../review-designx-submission/SKILL.md) for the pinned submission. Reuse validated approvals for the same contributor, template and content. If review is still needed, present the image checklist and validate the approved templates. A merge request alone does not approve individual templates.
2. Follow [Apply an authorized merge](../../review-designx-submission/SKILL.md#apply-an-authorized-merge) to apply only approved, validated templates to `xiabs/DesignX` on `main`. Verify previously applied entries before retrying. Publish the templates and indexes, verify the official commit, then save the applied update record in the private review Dataset.
3. Follow [Close the reviewed Discussion](../../review-designx-submission/SKILL.md#close-the-reviewed-discussion) when all items are handled and their decisions are recorded. Report the official commit link for an applied merge, the merged template IDs, any pending items and the Discussion status.
