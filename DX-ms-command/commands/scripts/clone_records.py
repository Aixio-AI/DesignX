"""Run the clone helper on systems without symbolic links."""
from pathlib import Path
import runpy

if __name__ == '__main__':
    runpy.run_path(str(Path(__file__).resolve().parents[1] / 'clone' / 'clone_records.py'), run_name='__main__')
