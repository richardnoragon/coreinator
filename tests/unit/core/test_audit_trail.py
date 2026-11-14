from unittest.mock import Mock

from src.core.audit_trail import AuditTrailService
from src.core.enhanced_config_manager import EnhancedConfigManager


def test_audit_trail_redacts_sensitive_metadata_keys():
    logger = Mock()
    trail = AuditTrailService(logger=logger)

    event = trail.log_security_operation(
        "login_attempt",
        status="error",
        metadata={
            "username": "alice",
            "password": "super-secret",
            "token": "abc123",
            "nested": {"api_key": "sensitive", "ok": "safe"},
        },
    )

    assert event.metadata["username"] == "alice"
    assert event.metadata["password"] == "***redacted***"
    assert event.metadata["token"] == "***redacted***"
    assert event.metadata["nested"]["api_key"] == "***redacted***"
    assert event.metadata["nested"]["ok"] == "safe"

    assert logger.log.called


def test_audit_trail_emits_file_and_config_events():
    logger = Mock()
    trail = AuditTrailService(logger=logger)

    file_event = trail.log_file_operation(
        "copy",
        status="success",
        resource="/tmp/source.txt",
        tool_name="File Catalog",
        metadata={"destination": "/tmp/target.txt"},
    )
    config_event = trail.log_config_operation(
        "setting_updated",
        resource="general.theme",
        metadata={"value_type": "string"},
    )

    assert file_event.event_type == "file_operation"
    assert file_event.component == "file"
    assert config_event.event_type == "config_operation"
    assert config_event.component == "config"
    assert logger.log.call_count == 2


def test_audit_trail_uses_explicit_actor_when_provided():
    logger = Mock()
    trail = AuditTrailService(logger=logger)

    event = trail.log_security_operation(
        "permission_change",
        actor="security-admin",
        metadata={"target": "config.general"},
    )

    assert event.actor == "security-admin"


def test_enhanced_config_defaults_use_12_month_audit_retention():
    defaults = EnhancedConfigManager._get_default_config(  # type: ignore[misc]
        object.__new__(EnhancedConfigManager)
    )

    assert defaults["database"]["log_retention_days"] == 365


def test_audit_trail_uses_default_context_for_actor_and_session():
    logger = Mock()
    trail = AuditTrailService(logger=logger)
    trail.set_context(actor="hub-user", session_id="hub-session-1")

    event = trail.log_file_operation("move", metadata={"path": "/tmp/a"})

    assert event.actor == "hub-user"
    assert event.session_id == "hub-session-1"
