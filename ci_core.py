"""Reproduce the dependency-free checks on Linux and Windows."""
from pathlib import Path
import subprocess
import sys

TESTS = (
    'test_xy.CLITests.test_tree',
    'test_xy.CLITests.test_catalog_matches_document',
    'test_xy.CLITests.test_files',
    'test_xy.CLITests.test_table',
    'test_xy.CLITests.test_documents',
    'test_workbook',
    'test_desktop_learning',
    'test_file_tools.Tools.test_notes',
    'test_file_tools.Tools.test_zip',
    'test_file_tools.Tools.test_crc',
    'test_executor_cli.ExecutorTests.test_reject_escape_and_overwrite',
    'test_executor_cli.ExecutorTests.test_partial_failure',
    'test_executor_cli.ExecutorTests.test_readback',
)

if __name__ == '__main__':
    root = Path(__file__).resolve().parent
    for args in (['check_notices.py'], ['-m', 'unittest', '-v', *TESTS]):
        subprocess.run([sys.executable, '-B', '-S', '-X', 'utf8', *args], cwd=root, check=True)
