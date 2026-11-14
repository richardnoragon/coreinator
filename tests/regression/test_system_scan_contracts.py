"""Exercise scan input validation and cleanup window construction."""
from datetime import datetime

import pytest
from PyQt5.QtCore import QCoreApplication, QEvent

from src.tools.system.diagnostics_monitoring.monitors.filesystem.scanner_engine import ScannerEngine


@pytest.mark.parametrize('paths', ['/', 42, [None]])
def test_invalid_paths_fail_without_scanning(paths, monkeypatch):
    engine = ScannerEngine()
    def unexpected(*args):
        pytest.fail('Invalid input must not start a scan')
    monkeypatch.setattr(engine, '_execute_scan', unexpected)
    result = engine.run_scan({'scan_paths': paths})
    assert result['success'] is False
    assert 'path strings' in result['error']
    assert not engine.is_scanning()


def test_scan_reports_actual_files_and_aware_timestamps(tmp_path):
    (tmp_path / 'example.txt').write_text('hello')
    engine = ScannerEngine()
    result = engine.run_scan({'scan_paths': [str(tmp_path)], 'parallel_workers': 1})
    assert result['success']
    assert result['statistics']['files_scanned'] == 1
    assert result['statistics']['bytes_scanned'] == 5
    assert result['duration_seconds'] >= 0
    assert datetime.fromisoformat(result['start_time']).utcoffset() is not None
    assert not engine.is_scanning()


def test_cleanup_window_constructs_with_real_components(qapp, tmp_path, monkeypatch):
    from src.tools.system.system_cleanup import system_cleanup_gui as module
    # Keep the safety manager's working directory within the test sandbox.
    monkeypatch.chdir(tmp_path)
    window = module.SystemCleanupGUI()
    try:
        assert window.centralWidget() is not None
        assert 'temp_files' in window.cleanup_tools
        assert window._format_size(1536) == '1.5 KB'
        assert window._loading_indicator is not None
        assert window.tab_widget.count() == 4
        for action in (window.run_system_check, window.check_disk_space,
                       window.run_memory_test, window.run_performance_benchmark):
            action()
            assert 'unavailable' in window.status_label.text().lower()
    finally:
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def test_symlink_targets_are_relative_to_link_and_cycles_terminate(tmp_path):
    root = tmp_path / 'root'
    target = tmp_path / 'target'
    root.mkdir()
    target.mkdir()
    (target / 'data.txt').write_text('data')
    (root / 'next').symlink_to('../target', target_is_directory=True)
    (target / 'back').symlink_to('../root', target_is_directory=True)
    (root / 'broken').symlink_to('missing')
    result = ScannerEngine().run_scan({'scan_paths': [str(root)], 'follow_symlinks': True})
    assert result['success']
    assert result['statistics']['files_scanned'] == 1
    assert result['statistics']['directories_scanned'] == 2
    links = {item['path']: item for item in result['results']['symlinks']}
    assert links[str(root / 'next')]['target_exists']
    assert not links[str(root / 'broken')]['target_exists']


def test_parallel_scan_counts_match_results(tmp_path):
    roots = [tmp_path / str(index) for index in range(4)]
    for root in roots:
        root.mkdir()
        for index in range(20):
            (root / f'{index}.txt').write_text('abc')
    result = ScannerEngine().run_scan({'scan_paths': [str(root) for root in roots]})
    assert result['statistics']['files_scanned'] == 80
    assert result['statistics']['bytes_scanned'] == 240
    assert len(result['results']['files']) == 80
