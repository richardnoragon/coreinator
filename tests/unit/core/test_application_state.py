from unittest.mock import Mock, patch

from src.core.application_state import build_application_state


def test_build_application_state_uses_shared_factories():
    logger = Mock()
    config_manager = Mock()
    preference_manager = Mock()

    with patch(
        "src.core.application_state._build_logger",
        return_value=logger,
    ), patch(
        "src.core.application_state._build_config_manager",
        return_value=config_manager,
    ), patch(
        "src.core.application_state._build_preference_manager",
        return_value=preference_manager,
    ):
        state = build_application_state("RFU.Test")

    assert state.logger is logger
    assert state.config_manager is config_manager
    assert state.preference_manager is preference_manager


def test_build_application_state_can_disable_optional_services():
    with patch("src.core.application_state._build_logger") as mock_logger:
        state = build_application_state(
            "RFU.Test",
            include_config=False,
            include_preferences=False,
            database_available=True,
        )

    assert mock_logger.called
    assert state.config_manager is None
    assert state.preference_manager is None
    assert state.database_available is True