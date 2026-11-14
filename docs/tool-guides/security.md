# Security Tools

These tools cover security settings, passwords, file encryption, permissions and a basic local scan. To open one, go to the hub's **Security** tab or the tool catalogue.

## Security Preferences (`security-preferences`)

- **Purpose.** Set the security-related defaults other tools start with, and check the installation's security basics.
- **Inputs.**
  - **Secure Delete defaults:** start with **Dry Run** on or off (default on), **Verify overwrites** on or off (default on), and the default deletion method, which fixes the number of overwrite passes: Single Pass (1), DoD 5220.22-M (3, the default), Random Pattern (7) or Gutmann (35). *Custom Pattern* cannot be the default because it needs a pattern each time.
  - **Privacy Cleaner:** the minimum age, in hours, of temporary files it offers to remove (1 to 8,760, default 24).
  - **Idle lock:** lock signed-in hub sessions after a number of idle minutes (1 to 1,440, default off / 10 minutes).
- **Outputs.** **Save** stores the Secure Delete and Privacy Cleaner values in the user's preference store (category `security-preferences`) and the idle-lock values in the application configuration (`identity` section). **Run Security Self-Check** fills a table with one row per check and a Pass, Warning, Fail or Skipped result:
  - **Preference store**: readable, and any saved security preferences are valid.
  - **Configuration folder permissions** and **Database file permissions**: fails if writable by every user, warns if group-writable or (database) readable by every user. Skipped on Windows, where POSIX permission bits do not apply.
  - **Cryptography backend**: `cryptography` imports and a Fernet encrypt/decrypt round trip succeeds.
  - **Encryption settings**: the saved encryption settings pass their own validation.
  - **Secure Delete defaults**: warns when dry run or verification is off by default.
  - **Idle lock**: warns when it is off, or on without an identity database (then it has no effect).
- **Dependencies.** PyQt5. The cryptography check needs `cryptography`; without it that check fails and says so.
- **Safety notes.** Secure Delete and Privacy Cleaner read these values when their windows open, so a window that is already open keeps its current values. The idle lock is read when the hub starts. **Restore Defaults** only changes the form until you click **Save**. Login lockout policy is handled by the identity services and admin tooling, not here. The self-check reads permissions and settings; it changes nothing.
- **Common errors.** *"Not saved: …"* when the preference store or configuration file cannot be written (nothing is reported as saved). If stored security preferences are damaged, the tools fall back to the defaults and the self-check reports the store as failed.
- **Entry point.** `src.tools.security.security_preferences.SecurityPreferencesGUI` (settings and checks in `src.tools.security.security_settings`) · Functional

## Password Generator (`password-generator`)

The aliases *Password Gen* and *password-gen* also open this tool.

- **Purpose.** Generate random passwords with Python's `secrets` module.
- **Inputs.** A length (4–128, default 16), character classes (upper case, lower case, digits, symbols), **Exclude ambiguous** (drops `0 O l 1 I`, on by default) and, for a batch, a count (1–50).
- **Outputs.** One password in the display field (a new one is generated when the window opens), or a batch in the text box. **Copy** puts the single password on the clipboard.
- **Dependencies.** None beyond PyQt5.
- **Safety notes.** Nothing is stored. Each character is drawn independently, so a password is not guaranteed to contain every selected class. The clipboard keeps a copied password until something else is copied.
- **Common errors.** *"Please select at least one character type!"*
- **Entry point.** `src.tools.security.password_generator.password_generator.SimplePasswordGeneratorGUI` · Functional

## Encrypt/Decrypt (`encrypt-decrypt`)

The alias *Encrypt / Decrypt* also opens this tool.

- **Purpose.** Password-based file encryption and decryption (Fernet: AES-128-CBC + HMAC-SHA256) using the shared `src.tools.security.core.encryption_logic` engine.
- **Inputs.** Files and a password. The **Dry Run (Preview Only)** checkbox lists the files that would be processed, names the scheme, and changes nothing.
- **Outputs.** Encrypting writes `<name>.encrypted` next to the source and keeps the original. Decrypting accepts `.encrypted` and legacy `.enc` files and writes the file without that suffix. A summary lists successful files and, for each failed file, a reason: *wrong password, or the file is corrupted*, *unsupported or damaged encrypted-file header*, *already encrypted*, *not an encrypted file*, *permission denied* or *file not found*.
- **File format and key derivation.**
  - New files start with a 30-byte header: the magic `CINATOR\0`, a format version byte (1), a KDF id byte (1 = PBKDF2-HMAC-SHA256), the iteration count (4 bytes, big-endian; currently 600,000) and a random 16-byte salt. The Fernet token follows.
  - The key is PBKDF2-HMAC-SHA256(password, salt, iterations). Each encryption uses a fresh salt, so encrypting the same file twice gives different output.
  - Decryption detects the format automatically. A file with the header uses the salt and iteration count stored in it; files claiming fewer than 600,000 or more than 10,000,000 iterations, or an unknown version or KDF, are rejected. A file without the header is treated as **legacy**: its key is the unsalted SHA-256 of the password, which is how older coreinator versions encrypted. Existing `.encrypted`/`.enc` files therefore still decrypt.
  - Changing any header byte changes the derived key or is rejected, and the Fernet HMAC check then fails, so tampering is detected.
  - Files encrypted by this version cannot be decrypted by older coreinator releases.
- **Dependencies.** `cryptography`.
- **Safety notes.**
  - The password and integrity check must pass before anything is written, and outputs are written to a temporary file and then renamed into place. A wrong password or a corrupted file never truncates or replaces an existing decrypted copy.
  - A successful decrypt **replaces** a file that already has the output name, and encrypting again replaces an existing `.encrypted` file.
  - Legacy files keep their weak, unsalted key until you decrypt them and encrypt them again.
  - Each password-based operation runs 600,000 PBKDF2 iterations (well under a second on current hardware). Whole files are read into memory, so very large files need matching RAM.
- **Common errors.** *"wrong password, or the file is corrupted"* next to a file in the summary. *"Please enter a password to … files."*
- **Entry point.** `src.tools.security.encryption.en_and_decrypt.EnAndDecryptGUI` · Functional

## Permissions Editor (`permissions-editor`)

- **Purpose.** View and change file or folder permissions: POSIX mode bits, or the read-only flag on Windows.
- **Inputs.** A file or directory, and the desired permissions.
- **Outputs.** Updated permissions.
- **Dependencies.** None beyond PyQt5. The work goes through the shared `src.core.permission_operations` service.
- **Safety notes.** A read-only plan is built and shown before you confirm. **Undo** restores the previous mode, but only if the target has not changed in the meantime.
- **Common errors.** *"Failed to load permissions"*: the path is gone or you are not the owner. Changing permissions on system files needs elevated rights.
- **Entry point.** `src.tools.system.permissions.permissions_editor.PermissionsEditorGUI` · Functional

## Security Scanner (`security-scanner`)

The aliases *Security Scan* and *security-scan* also open this tool.

- **Purpose.** A quick local overview with four optional checks, all on by default:
  - **System Information:** OS, release, machine type, Python version and hostname.
  - **Network Ports:** a TCP connect test on `localhost` for 13 common ports (21, 22, 23, 25, 53, 80, 110, 143, 443, 993, 995, 3389, 5900).
  - **File Permissions:** whether you can read, write or enter `~/Documents`, `~/Downloads`, `/etc` and `/var` (on Windows, `Documents`, `Downloads` and `C:\Windows\System32`).
  - **Running Processes:** the first lines of `ps aux` (`tasklist` on Windows), in the order the command prints them.
- **Inputs.** The checks to run, then **Start Security Scan**.
- **Outputs.** A plain-text report in the results box. **Clear Results** empties it. Nothing is saved or exported.
- **Dependencies.** None beyond PyQt5. The process check needs `ps` or `tasklist` on `PATH`.
- **Safety notes.** Read-only, and it only probes your own machine. It does not look for vulnerabilities, malware or misconfiguration: results are raw facts to review, not findings. The process list is not sorted by resource use.
- **Common errors.** *"Please select at least one scan type!"* *"Could not retrieve process list"*: `ps` or `tasklist` is missing. A failing check reports *"… scan error: …"* in the report and the other checks still run.
- **Entry point.** `src.tools.security.security_scanner.security_scanner.SimpleSecurityScannerGUI` · Functional (basic checks)
