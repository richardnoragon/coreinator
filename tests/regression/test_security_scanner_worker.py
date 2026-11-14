"""Security scan execution must remain available with normal UI strings."""

from src.tools.security.security_scanner.security_scanner import SecurityScanWorker


def test_security_scan_emits_results_and_completion(monkeypatch):
    worker = SecurityScanWorker(["system_info"])
    monkeypatch.setattr(worker, "scan_system_info", lambda: "System scan result")
    results, progress, statuses = [], [], []
    worker.result_ready.connect(results.append)
    worker.progress_updated.connect(progress.append)
    worker.status_updated.connect(statuses.append)
    worker.run()
    assert results == ["System scan result"]
    assert progress == [0, 100]
    assert statuses[-1] == "Scan completed"
