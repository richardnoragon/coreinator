"""
Theme Security Framework for coreinator Hub

This package provides comprehensive security features for theme data:
- Fernet encryption for theme storage
- Integrity validation and corruption detection
- Access control and audit logging
- Automatic backup and recovery systems
- Key management with OS keyring integration
"""

try:
    from .theme_security_manager import ThemeSecurityManager as _ThemeSecurityManager

    ThemeSecurityManager: type[_ThemeSecurityManager] | None = _ThemeSecurityManager
except ImportError:  # Fallback for optional dependencies such as cryptography
    ThemeSecurityManager = None

try:
    from .theme_encryption import ThemeDataEncryption as _ThemeDataEncryption

    ThemeDataEncryption: type[_ThemeDataEncryption] | None = _ThemeDataEncryption
except ImportError:  # Optional cryptography dependency may be missing
    ThemeDataEncryption = None

try:
    from .theme_validator import ThemeIntegrityValidator as _ThemeIntegrityValidator

    ThemeIntegrityValidator: type[_ThemeIntegrityValidator] | None = _ThemeIntegrityValidator
except ImportError:
    ThemeIntegrityValidator = None

try:
    from .theme_access_control import ThemeAccessController as _ThemeAccessController

    ThemeAccessController: type[_ThemeAccessController] | None = _ThemeAccessController
except ImportError:
    ThemeAccessController = None

try:
    from .theme_backup import ThemeBackupManager as _ThemeBackupManager

    ThemeBackupManager: type[_ThemeBackupManager] | None = _ThemeBackupManager
except ImportError:
    ThemeBackupManager = None

__all__ = [
    "ThemeAccessController",
    "ThemeBackupManager",
    "ThemeDataEncryption",
    "ThemeIntegrityValidator",
    "ThemeSecurityManager",
]
