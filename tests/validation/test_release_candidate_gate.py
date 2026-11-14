import importlib


def test_release_candidate_gate_reaches_startup_and_manifest_checks():
    module = importlib.import_module("scripts.verification.release_candidate_gate")

    result = module.run_candidate_checks()

    assert result["startup_ok"] is True
    assert result["tool_manifest_ok"] is True
    assert result["optional_dependency_policy_ok"] is True
    assert result["module_identity_ok"] is True, result["module_identity"]
    assert result["shared_services_ok"] is True, result["shared_services"]
    assert result["summary"]["pass"] is True
