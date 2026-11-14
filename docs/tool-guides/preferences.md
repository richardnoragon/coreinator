# Preferences Tools

## Preference Portability (`preference-portability`)

- **Purpose.** Export a user's coreinator preferences to a file, and import them on another machine or for another user.
- **Inputs.**
  - **Export:** a user ID, optional categories, a destination file and an optional passphrase.
  - **Import:** an export file, a target user and a passphrase if the file is encrypted.
- **Outputs.** A `.json` file, or `.json.aes` when encrypted. After an import, you see how many preferences were applied and how many were skipped.
- **Dependencies.** Encrypted export and import need `pyAesCrypt`. Without it, those options are disabled and plain JSON still works.
- **Safety notes.**
  - An unencrypted export is readable by anyone who has the file, so prefer encryption when you move it between machines.
  - Imports are validated against each preference contract, and invalid values are skipped rather than applied.
- **Common errors.** *"User ID is required."* *"Enter a passphrase when encryption is enabled."* *"Selected file does not exist."*
- **Entry point.** `src.tools.preferences.portability_launcher.PreferencePortabilityGUI` · Functional
