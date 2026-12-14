"""Preview official template updates for a workspace and its existing personal Dataset."""

import argparse
from importlib import import_module
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[3]
PLATFORM = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PLATFORM / "commands"))
sys.path.insert(0, str(PLATFORM / "designx-dataset-release" / "scripts"))


def preview_templates(directory, scope="both"):
    """Keep each destination usable when the other is unavailable."""
    available = []
    result = {"available": available}
    official_revision = None
    if scope in ("both", "local"):
        try:
            local = import_module("sync-local.sync_records").sync_local(directory, dry_run=True)
            for key in ("added", "changed", "removed"):
                local[key] = len(local[key])
            official_revision = local["source"]["revision"]
            result["local"] = local
            if local["updated"]:
                available.append("local")
        except Exception as error:
            result["local"] = {"status": "unavailable", "reason": str(error)}

    if scope in ("both", "personal"):
        try:
            from huggingface_hub import get_token
            from pull.pull_records import selected_source

            if get_token():
                personal = import_module("sync-upstream.sync_records").sync_upstream(
                    repo=selected_source(Path(directory), None), dry_run=True, expected_upstream=official_revision,
                )
                result["personal"] = personal
                if personal["files"]:
                    available.append("personal")
            else:
                result["personal"] = {"status": "signed-out"}
        except Exception as error:
            result["personal"] = {"status": "unavailable", "reason": str(error)}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT)
    parser.add_argument("--scope", choices=("local", "personal", "both"), default="both")
    args = parser.parse_args()
    print(json.dumps(preview_templates(args.directory, args.scope)))


if __name__ == "__main__":
    main()
