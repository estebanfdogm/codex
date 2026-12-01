"""Run informational delivery exclusively in Actions; keep journal untouched."""
import json
import os
from pathlib import Path
from action_state import get
from sportsvalue.information import restore_receipts, run_information


if __name__ == '__main__':
    try:
        if os.environ.get('GITHUB_ACTIONS') != 'true':
            raise RuntimeError('Daily information runs exclusively in GitHub Actions.')
        receipts = restore_receipts(get, os.environ['GITHUB_REPOSITORY'], os.environ['GITHUB_RUN_ID'], os.environ.get('GITHUB_RUN_ATTEMPT', '1'))
        result = run_information(receipts=receipts)
        print(json.dumps(result))
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as summary:
            summary.write(Path(result['report']).read_text(encoding='utf-8'))
    except Exception as error:
        safe = str(error) if isinstance(error, RuntimeError) else type(error).__name__
        raise SystemExit(f'Information report failed: {safe}') from None
