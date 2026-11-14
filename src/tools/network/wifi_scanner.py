"""Real Wi-Fi discovery behind a platform adapter; unsupported hosts fail clearly."""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
from dataclasses import dataclass
from typing import Protocol


class WifiScanError(RuntimeError):
    """Discovery could not obtain reliable results from the host."""


@dataclass(frozen=True)
class WifiNetwork:
    ssid: str
    bssid: str
    signal_percent: int | None
    security: str


class WifiScanner(Protocol):
    @property
    def unavailable_reason(self) -> str | None: ...

    def scan(self) -> list[WifiNetwork]: ...


def _split_nmcli_row(row: str) -> list[str]:
    fields: list[str] = []
    current: list[str] = []
    escaped = False
    for char in row:
        if escaped:
            current.append(char)
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == ":":
            fields.append("".join(current))
            current = []
        else:
            current.append(char)
    if escaped:
        raise WifiScanError("NetworkManager returned an incomplete escaped field")
    fields.append("".join(current))
    return fields


class NmcliWifiScanner:
    """Read NetworkManager's escaped, machine-readable access-point list."""

    unavailable_reason: str | None = None

    def __init__(self, executable: str):
        self.executable = executable

    def scan(self) -> list[WifiNetwork]:
        try:
            result = subprocess.run(
                [self.executable, "--wait", "10", "--terse", "--escape", "yes",
                 "--fields", "SSID,BSSID,SIGNAL,SECURITY", "device", "wifi", "list",
                 "--rescan", "yes"],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=20, check=False, env={**os.environ, "LC_ALL": "C"},
            )
        except subprocess.TimeoutExpired as exc:
            raise WifiScanError("Wi-Fi discovery timed out; check NetworkManager and the wireless adapter") from exc
        except OSError as exc:
            raise WifiScanError(f"Could not run NetworkManager Wi-Fi discovery: {exc}") from exc
        if result.returncode:
            detail = result.stderr.strip() or f"exit status {result.returncode}"
            raise WifiScanError(f"NetworkManager Wi-Fi discovery failed: {detail}")
        networks: list[WifiNetwork] = []
        for row in result.stdout.splitlines():
            if not row:
                continue
            fields = _split_nmcli_row(row)
            if len(fields) != 4:
                raise WifiScanError("NetworkManager returned an unexpected access-point record")
            ssid, bssid, signal, security = fields
            if signal in ("", "--"):
                percent = None
            else:
                try:
                    percent = int(signal)
                except ValueError as exc:
                    raise WifiScanError("NetworkManager returned an invalid signal strength") from exc
                if not 0 <= percent <= 100:
                    raise WifiScanError("NetworkManager signal strength is outside 0–100%")
            networks.append(WifiNetwork(ssid, bssid, percent, security or "Open"))
        return networks


class UnavailableWifiScanner:
    def __init__(self, reason: str):
        self.unavailable_reason = reason

    def scan(self) -> list[WifiNetwork]:
        raise WifiScanError(self.unavailable_reason)


def get_wifi_scanner() -> WifiScanner:
    if platform.system() != "Linux":
        return UnavailableWifiScanner("Wi-Fi discovery is currently supported on Linux with NetworkManager")
    executable = shutil.which("nmcli")
    if not executable:
        return UnavailableWifiScanner("Wi-Fi discovery requires NetworkManager's nmcli command")
    return NmcliWifiScanner(executable)
