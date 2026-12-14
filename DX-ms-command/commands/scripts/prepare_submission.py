"""Prepare a personal operations.json before publishing a staged Dataset with Git."""

import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from push.push_records import prepare_submission_log


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', required=True)
    parser.add_argument('--expected-parent', required=True)
    parser.add_argument('--path', default='.')
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('--prior-folder', action='append', default=[])
    args = parser.parse_args()
    try:
        from ms_hub import ModelScopeApi, get_token
        api = ModelScopeApi(endpoint='https://www.modelscope.cn', token=get_token())
        prepare_submission_log(api, args.repo, args.expected_parent, args.path,
                               args.directory.expanduser(), args.prior_folder)
    except (ImportError, OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
