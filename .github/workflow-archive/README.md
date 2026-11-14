# Retired workflows

`tests.yml` and `ci-cd.yml` were moved here on 2026-10-02, preserving their
contents for reference. They targeted `main`, used Python 3.8–3.11 matrices,
and duplicated validation outside the release gate. The active `tests.yml` now retains only security audits, targets `master`, and audits both dependency manifests. The network CI workflow
also tolerated failed checks and contained automatic release creation.

The active replacement is `../workflows/release-gate.yml`: all eight checks
run on Linux with Python 3.14 for pushes and pull requests to `master`.
The existing integration and harmonization workflows remain supplemental
Python 3.12 coverage. Cross-platform acceptance remains a follow-up before the old platform matrix can be restored.
