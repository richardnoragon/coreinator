# Obsolete test archive

The user authorized archiving tests for removed application APIs and historical
mock-only implementations, while repairing tests for supported tools. Files are
preserved here outside pytest's test directories rather than deleted.

`inventory.json` records each original path, SHA-256 hash, archive path, and reason.
It also records retained coverage and repaired current tests. An archived test is
historical evidence, not a passing test or a supported application contract.

The current suites remain subject to the full release gate. Successful test
collection alone does not establish that the application passes validation.
