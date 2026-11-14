# coreinator naming

The application's display name is **coreinator**, replacing Richard's File Utilities and its RFU branding.

## UI and documentation

- `src/core/constants.py` defines `APP_NAME` and `APP_TITLE` for the display name.
- `src/rfu/ui_strings.py` contains shared window titles.
- `src/rfu/legacy_strings.json` contains additional localized UI text. Its keys remain stable so widget bindings and translation packs keep working.
- Launchers, sign-in screens, About dialogs, welcome text, tool windows, and help text use coreinator.
- Documentation uses coreinator in prose. Existing paths, code identifiers, and historical attribution can still contain RFU.

## Compatibility

The rename does not migrate user data or rename the project directory. Preserve `src.rfu`, RFU class names, environment variables, logger names, configuration keys and paths, and database names.

Qt's application display name is separate from its settings identity. `APP_SETTINGS_NAME` and `APP_ORGANIZATION` preserve the previous identity for the main launcher; the standalone explorer also preserves its previous application and organization identifiers. Use the display name in new UI text, and keep existing storage identifiers stable.

Documentation filenames and links retain their existing targets. User-installed translation packs may override the bundled text and can be updated separately by their owners.

The canonical headless switch is `COREINATOR_HEADLESS`; `CORE_INATOR_HEADLESS` remains a fallback for existing scripts. The local workspace is `coreinator.code-workspace`, and the canonical remote is `https://github.com/richardnoragon/coreinator.git`. Project code uses GPL-3.0-only.
