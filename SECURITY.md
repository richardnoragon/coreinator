# Security Policy

coreinator is a GPL-3.0-only desktop application with a modular Python and PyQt5 codebase, local data storage, and compatibility-sensitive legacy identifiers. This policy describes the current security posture and the expectations for reporting and handling security issues.

## Supported Versions

Security fixes are prioritized for the current supported project line documented in the repository requirements and user guides.

- Python: 3.7+ is the documented baseline in the repository docs and requirements context.
- PyQt5: 5.15.x is the GUI framework baseline used by the project.
- Operating systems: Windows, macOS, and Linux are the supported desktop targets.

When a security issue affects a library or runtime that is below the current supported baseline, the project may still review it if the issue can impact the shipped application or the documented installation path.

## Vulnerability Reporting

Report security issues privately rather than opening a public issue when the problem could expose user data, secrets, or system access.

Recommended report contents:

- A short summary of the issue.
- The affected version, module, screen, or workflow.
- Steps to reproduce.
- The impact on confidentiality, integrity, availability, or data loss.
- Any proof-of-concept details, logs, or screenshots that help reproduce the issue.

If you are unsure whether a problem is security-related, report it privately anyway. The maintainer can triage it from there.

## Data Storage

coreinator primarily stores data locally on the user’s machine. Depending on the feature, that may include:

- Application configuration and compatibility settings.
- Local caches, logs, and temporary workflow files.
- Optional database-backed state for feature modules.
- User-selected documents, archives, metadata, and generated outputs.

Security guidance for stored data:

- Treat local logs and caches as potentially sensitive.
- Avoid storing secrets in plain text when a feature offers a secure alternative.
- Preserve compatibility identifiers such as RFU-related paths, database names, and logger names unless a deliberate migration is planned.
- Limit access to project data directories to the current user account or the minimum required system role.

## Backup Recommendations

Back up before making changes that could affect configuration, databases, or stored content.

Recommended backups:

- Export or copy the configuration directory before major upgrades.
- Back up local databases before schema changes or migration work.
- Save copies of important user data before running bulk file operations, cleanup tools, or destructive workflows.
- Keep a restore point or archive of the last known-good application state before testing high-risk changes.

Practical guidance:

- Prefer versioned backups for configuration and schema-sensitive data.
- Verify that backups can be restored before relying on them for a production-like workflow.
- Keep backups separate from the working data directory when possible.

## Handling of Sensitive Data

- Use encryption features where the application provides them.
- Do not commit secrets, API keys, tokens, or personal data into the repository.
- Be careful when sharing logs or screenshots because they can expose filesystem paths, usernames, or internal identifiers.
- If a feature needs security-sensitive data for testing, use disposable test values.

## Security Expectations for Contributors

- Treat security-sensitive behavior as part of the public contract for the application.
- Prefer explicit adapters and shared services when handling encryption, storage, authentication-like workflows, or sensitive file operations.
- Add regression coverage when fixing a security issue so the behavior does not return.
- Document any compatibility tradeoffs that affect storage, naming, or user workflows.

## Relationship to Other Project Documents

- [README](README.md)
- [CONTRIBUTING](CONTRIBUTING.md)
- [DECISIONS](DECISIONS.md)
- [TESTING](TESTING.md)

## Scope

This policy covers the repository-level application and supporting tools. It does not replace platform-specific or feature-specific security notes that may exist deeper in the documentation tree.