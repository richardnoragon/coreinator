"""Launch every matrix entry in isolation; this is not full action coverage.

Each tool launches in its own interpreter (``scripts/quality/smoke_tool_inventory.py``).
Interpreter start-up dominates, so the selected launches run concurrently in a
session fixture and every parametrized test checks its own tool's evidence.
"""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOLS = json.loads((ROOT / 'docs/tool-capability-matrix.json').read_text())['tools']
_TEST_NAME = 'test_inventory_window_launch_health_and_visibility'


def _launch(tool_id, workdir):
    return subprocess.run(
        [sys.executable, str(ROOT / 'scripts/quality/smoke_tool_inventory.py'), tool_id, str(workdir)],
        cwd=ROOT, capture_output=True, text=True, timeout=60,
        env={**os.environ, 'PYTHONPATH': str(ROOT)},
    )


@pytest.fixture(scope='session')
def smoke_results(request, tmp_path_factory):
    selected = [
        item.callspec.params['tool_id']
        for item in request.session.items
        if item.originalname == _TEST_NAME and hasattr(item, 'callspec')
    ]
    workers = max(2, min(8, os.cpu_count() or 2))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            tool_id: pool.submit(_launch, tool_id, tmp_path_factory.mktemp(f'smoke-{tool_id}'))
            for tool_id in selected
        }
        return {tool_id: future.result() for tool_id, future in futures.items()}


@pytest.mark.parametrize('tool_id', [row['id'] for row in TOOLS])
def test_inventory_window_launch_health_and_visibility(tool_id, smoke_results):
    result = smoke_results[tool_id]
    assert result.returncode == 0, result.stdout + result.stderr
    lines = [line for line in result.stdout.splitlines() if line.startswith('RFU_SMOKE_RESULT ')]
    assert lines, result.stdout + result.stderr
    evidence = json.loads(lines[-1].split(' ', 1)[1])
    assert evidence == {'id': tool_id, 'launch': True, 'healthy': True, 'visible': True, 'fallback_retains_state': True, 'retry_validated': True, 'return_to_hub': True}
