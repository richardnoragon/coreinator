# Network Tools

These tools cover connectivity checks, scanning, file transfer between coreinator clients and bookmarks. To open one, go to the hub's **Network** tab or the tool catalogue.

## Network Connectivity (`network-connectivity`)

- **Purpose.** Connectivity probes and port-range scans.
- **Current state.** **Operational baseline.** The tool now performs real connectivity probes and port-range scans, with separate advanced workflows described below.
- **Entry point.** `src.tools.network.connectivity.network_connectivity.NetworkConnectivityGUI` · **Functional baseline**

## Advanced Network Tools window

The standalone window (`python -m src.tools.network.gui`) provides TCP connect scans, bandwidth monitoring, host discovery, and Wi-Fi discovery.

- Bandwidth readings come from actual active-interface counters.
- Wi-Fi discovery currently supports Linux with NetworkManager's `nmcli` command. Other platforms and missing/unavailable backends produce a clear unavailable message. The scanner reports real SSIDs and signal percentages; it does not generate sample networks.
- Host discovery tests TCP port 22 on up to 20 hosts and measures response time. It does not claim to find every live host or invent hostnames.
- TCP SYN/UDP, banner grabbing, and stealth scanning are not implemented by this window. Its controls expose those limits.
- The older Wi-Fi analysis engine does not implement access-point discovery and explicitly reports that limitation. Advanced channel/interference analysis remains incomplete.

Adapter and measurement tests use controlled command output and counter samples. A live hardware scan and native Windows/macOS adapters have not been validated.

## Network Scanner (`network-scanner`)

- **Purpose.** TCP and UDP port scanning of a host, with presets for common ports (1–1000), web ports (80–443) or all ports.
- **Current state.** **Operational baseline.** Host resolution, validation and port probing are implemented for the standard scan flow; the UI remains lightweight and intentionally conservative.
- **Safety notes.** Scan only hosts you are authorized to test.
- **Entry point.** `src.tools.network.scanner.network_scanner.NetworkScannerGUI` · **Functional baseline**

## Network Transfer (`network-transfer`)

- **Purpose.** Send files, folders, saved *collections* and application settings between coreinator clients on a network, and receive them. It keeps a transfer history.
- **Inputs.**
  - **Send:** files, a folder or a collection, plus the target host and port.
  - **Receive:** a listening port and a receive folder.
- **Outputs.** Transferred files in the receive folder and history records. Received configuration files are saved separately, never applied automatically.
- **Dependencies.**
  - `cryptography` for AES-GCM message protection. **Without it, the tool falls back to a development-only obfuscation mode that is not secure.**
  - The shared database for history. Without it, history is not saved.
- **Safety notes.**
  - Paths are validated against traversal, symlink loops and forbidden system directories.
  - File types and sizes are checked before sending.
  - Only run the receiver on trusted networks, and stop it when you are done.
- **Common errors.** *"Database manager not available. Transfer history will not be saved."* Connection refused means the receiver is not running or a firewall is blocking the port.
- **Entry point.** `src.tools.network.transfer.network_transfer.NetworkTransferGUI` · Functional

## Bookmark Manager (`bookmark-manager`)

- **Purpose.** Keep, tag, organize and search web bookmarks across browsers.
- **Inputs.** Bookmarks you add by hand, or browser exports in HTML, JSON or CSV format.
- **Outputs.** Bookmarks stored in SQLite, and exports to HTML, JSON or CSV.
- **Dependencies.** None beyond PyQt5.
- **Safety notes.** Imports never change your browser. Deleting a bookmark removes it from coreinator's store only.
- **Common errors.** The import fails when a JSON file has no recognizable `url` or `title` fields.
- **More detail.** [BOOKMARK_MANAGER_USER_GUIDE.md](../BOOKMARK_MANAGER_USER_GUIDE.md).
- **Entry point.** `src.tools.network.bookmarks.bookmark_manager.BookmarkManagerGUI` · Functional
