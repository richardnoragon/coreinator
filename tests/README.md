# Testing Guide for Core-inator

This document describes how to run tests and contribute new tests to the Core-inator project.

## Quick Start

Run all tests (headless):
```bash
QT_QPA_PLATFORM=offscreen CORE_INATOR_HEADLESS=1 pytest -p no:randomly
```

Coverage needs the optional `pytest-cov` plugin (`pip install pytest-cov`, then
add `--cov=src`).

Run tests without GUI tests (useful for CI environments):
```bash
pytest -m "not gui"
```

Run specific test categories:
```bash
# Unit tests only
pytest tests/unit/

# Integration tests only  
pytest tests/integration/

# Validation tests only
pytest tests/validation/
```

## Startup and Integration Regression Suite

Run this suite before every commit:

```bash
python -m pytest tests/regression -q
```

The suite covers startup import safety, module discovery, import boundaries (as ratchets), optional-dependency degradation and compatibility contracts. It is hermetic, using a temporary config directory and database, and it is part of the release gate. See [TESTING.md](../TESTING.md#the-regression-suite-testsregression).

The maintained CI-level set is:

```bash
python -m pytest tests/harmonization tests/unit/core tests/acceptance \
  tests/validation/test_release_candidate_gate.py tests/test_release_check_command.py tests/regression -q
```

## Test Structure (Updated Organization)

### 🧪 Unit Tests (`tests/unit/`)
- `test_bookmark_simple.py` - Basic bookmark functionality
- `test_file_finder.py` - File finder component tests
- `test_size_analyzer_*.py` - Size analyzer unit tests
- Individual component isolation tests

### 🔗 Integration Tests (`tests/integration/`)
Organized by tool; `conftest.py` sandboxes the config directory, database and tool log directories:
- **advanced_folders/**: `DirectoryBrowserWidget` behaviour, accessibility and lifecycle
- **network_complex/**: network connectivity complex `LoggingService` (collectors, search, export)
- **privacy_tools/**: cookie deletion (counts, filters, backups, running-browser guard) and secure empty trash
- **size_analyzer/**: `SizeAnalyzer` end-to-end workflows, cancellation and stress
- **identity/**: shared identity helpers used by `tests/performance`
- **scripts/environment_manager.py** + **environments/**: CI integration environment setup

### 🔒 Security Tests (`tests/security/`)
- `test_network_transfer_security_verification.py` - Network Transfer encryption, tamper detection and path containment

### ✅ Release Gate Check (`tests/validation/`)
- `test_release_candidate_gate.py` - Candidate build validation (part of the release gate)

### Top-Level Tests (`tests/`)
- `test_basic.py` - Error handler singleton and basic widget creation
- `test_compress_decompress.py` - ZIP/TAR archive helpers of the compression tool
- `test_config_manager.py` - `ConfigManager` legacy-compatible API (save/update/backup/restore)
- `test_directory_security.py` - Directory security: validation, sanitising, PII, encryption, permissions, audit
- `test_encryption.py` - `EncryptionLogic`, `EncryptionConfig` and `EncryptionLogger`
- `test_gui_integration_simple.py` - Advanced Folders toolbar and menu managers
- `test_log_manager.py` - `LogManager` file logging, rotation, filters and exceptions
- `test_network_connectivity_integration.py` - Network tool configuration, logging and status
- `test_release_check_command.py` - Composition and reporting of `coreinator.release_check`
- `test_secure_delete.py` - `SecureDeleteLogic` file and directory wiping
- `test_settings_persistence.py` - Advanced Folders configuration persistence
- `test_size_analyzer.py` - `SizeAnalyzer` analysis and export
- `test_week6_simplified.py` - Advanced Folders preview pane, shortcuts, accessibility, backend chain

## Writing New Tests

### Test Categories

- Unit Tests: Test individual components in isolation
- Integration Tests: Test component interactions
- GUI Tests: Test user interface components
- Acceptance Tests: Test complete user workflows

### Test Markers

Use pytest markers to categorize tests:
```python
@pytest.mark.gui  # For GUI tests
@pytest.mark.slow  # For time-consuming tests
@pytest.mark.integration  # For integration tests
```

### Test Utilities

Shared fixtures live in `tests/conftest.py`:
- `qapp` - the session `QApplication` (or use pytest-qt's `qtbot`)
- `isolated_app_state` - points HOME, the platform config/data variables and
  `RFU_CONFIG_DIR` at `tmp_path`, runs the test from a temporary working
  directory and gives it fresh configuration and database singletons. Use it
  (`pytestmark = pytest.mark.usefixtures("isolated_app_state")`) for anything
  that touches `ConfigManager`, the preference store or the database.
- `tmp_path` (pytest built-in) for files the test creates

Top-level test modules are additionally imported against a throw-away
configuration directory and database, because importing parts of `src` opens
both at import time.

### Best Practices

1. Use meaningful test names that describe the scenario
2. Follow the Arrange-Act-Assert pattern
3. Clean up resources in tearDown
4. Mock external dependencies
5. Keep tests independent
6. Use appropriate assertions
7. Add docstrings to test methods

### Example Test

```python
import pytest

pytestmark = pytest.mark.usefixtures("isolated_app_state")


def test_feature(tmp_path):
    """Test specific feature"""
    # Arrange
    source = tmp_path / "input.txt"
    source.write_text("test")

    # Act
    result = process_file(source)

    # Assert
    assert result == expected_output
```

## Continuous Integration

Tests are automatically run on:
- Pull request creation
- Push to main branch
- Daily scheduled runs

CI skip markers:
- Add `[skip ci]` to commit message to skip CI
- Use `@pytest.mark.skipif` for environment-specific tests

## Troubleshooting

Common issues and solutions:

1. GUI tests failing in CI:
   - Use `--no-gui` flag
   - Ensure DISPLAY is set in CI environment

2. Tests hanging:
   - Check for infinite loops
   - Verify cleanup in tearDown
   - Use timeouts for long operations

3. Resource cleanup issues:
   - Use `tmp_path` and the `isolated_app_state` fixture
   - Implement proper tearDown methods
   - Use context managers when possible

## Contributing Tests

1. Create new test file in `tests` directory
2. Follow existing test patterns
3. Register new markers in `tests/pytest.ini` and the root `pytest.ini`
4. Update this documentation
5. Submit pull request