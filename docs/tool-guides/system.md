# System Tools

These tools cover processes, the clipboard, diagnostics, system information, cleanup, software maintenance and storage. To open one, go to the hub's **System** tab or the tool catalogue.

## Process Monitor (`process-monitor`)

- **Purpose.** List running processes with their CPU and memory use. You can filter, sort and auto-refresh every 3 s.
- **Inputs.** An optional name filter.
- **Outputs.** A live process table.
- **Dependencies.** **`psutil` is required.** Without it, the tool is reported unavailable.
- **Safety notes.** Read-only: it does not end processes.
- **Common errors.** *"Could not retrieve process list"*: some processes need administrator rights to inspect.
- **Entry point.** `src.tools.system.process_monitor.process_monitor.ProcessMonitorGUI` · Functional

## Enhanced Clipboard (`enhanced-clipboard`)

- **Purpose.** Keep a history of text you copy, store text in five named slots, transform clipboard text (upper, lower and title case, remove spaces, remove empty lines, sort lines, word count) and analyse what is on the clipboard.
- **Inputs.** Text copied anywhere while the window is open (recorded automatically when **Auto Monitor** is on), the history size (10–200, default 50) and text typed in the editor on the **Text Tools** tab.
- **Outputs.** The history list (most recent first; copying the same text again moves it to the top), the slot list, and the system clipboard itself: double-clicking a history entry or **Copy Selected to Clipboard** puts it back on the clipboard, **Restore *n*** copies a slot to the clipboard, and the text tools write their result back to the clipboard while **Write results to clipboard** is ticked. If the editor is empty, the tools work on the clipboard text. **Data Analysis** reports the kind of text (URL, path, e-mail, number, token-like), counts, the clipboard formats and their sizes, and history statistics.
- **Dependencies.** None beyond PyQt5.
- **Safety notes.** The tool reads and writes the **system clipboard**. History and slots are kept **in memory only** and are discarded when the window closes; nothing is written to disk. The history can still hold passwords or other secrets you copied while the window was open, so use **Clear History** or close the window after copying sensitive text. Content that a password manager marks as concealed (for example `x-kde-passwordManagerHint` or `org.nspasteboard.ConcealedType`) is not recorded. Text already on the clipboard when the window opens is not recorded.
- **Limitations.** Text only: images, files and rich-text formatting are not recorded (the data-types report still lists them). Entries over about 1 MB of text are skipped. Clearing the history does not clear the system clipboard.
- **Common errors.** *"Slot n is empty"*: save to the slot first. *"The clipboard has no text"*: the clipboard holds an image or nothing.
- **Entry point.** `src.tools.system.enhanced_clipboard.enhanced_clipboard_gui.EnhancedClipboardGUI` · Functional (text only; in-memory history)

## System Diagnostics (`system-diagnostics`)

- **Purpose.** Quick, read-only health and hardware checks with measured values: system information, CPU / memory sampling, hardware tests, simple network tests and rated health checks.
- **Inputs.** The check you choose to run. For the disk throughput test, a size of 1–64 MB (default 16 MB). For network tests, a host and a TCP port you type in.
- **Outputs.** Results in each tab, each line rated **PASS / WARN / FAIL** (or INFO / UNAVAILABLE) with the measured values, and a summary in the status bar. **Export Report** saves everything run in the session (plus system information, the thresholds and any performance samples) as JSON or plain text.
  - *System Information:* OS, Python, CPU count, total memory and boot time.
  - *Performance:* **Start Monitoring** samples CPU and memory use once a second while the window is open and shows the last 120 samples with min / average / max.
  - *Hardware:* CPU (cores, frequency, a 0.5 s utilisation sample, load average where the OS has one), memory and swap, disk usage per partition with free-space warnings, a timed write / read of a scratch file, and GPU details via `nvidia-smi`.
  - *Network:* interface list and addresses, DNS lookup of the host, and TCP connect latency to host:port (5 attempts, 2 s timeout each).
  - *Health Check:* **Quick Health Check** (also the **Quick Check** button) rates CPU (0.3 s sample), memory, swap and free space on the system, home and temp volumes. **Full Health Scan** samples CPU for 1 s, checks every partition and adds load average and temperature sensors. **Full System Scan** runs the hardware checks (without the disk write test), the interface list and the full health scan.
- **Thresholds.** CPU and memory: warn at 85 %, fail at 95 %. Swap: warn at 50 %, fail at 80 %. Free disk space: warn below 15 %, fail below 5 % (read-only filesystems are listed but not rated). Load average per CPU: warn at 1.5, fail at 3. Temperature: warn at 80 °C, fail at 95 °C. They are listed on the **Health Check** tab and in exported reports; they cannot be changed yet.
- **Dependencies.** **`psutil`** (a declared dependency). GPU details need NVIDIA's `nvidia-smi` on `PATH`.
- **Safety notes.** Read-only except the disk throughput test, which writes one file of at most 64 MB inside a new temporary folder and deletes it, including when cancelled. Network tests only contact the host you enter: a DNS lookup and TCP connections that are opened and closed without sending data. Nothing is contacted on its own. Longer checks run in the background with a progress bar and **Cancel**; only one runs at a time.
- **Limitations.** No GPU information without `nvidia-smi` (AMD, Intel and Apple GPUs are reported as not detectable). Disk read speed may come from the OS cache. There is no internet speed test, SMART data or scheduled checks. For live process data use **Process Monitor**; for live drive capacity and activity use **Storage Monitor**.
- **Common errors.** *"Another diagnostic is still running"*: wait or cancel it first. *"Could not resolve"* / *"Could not connect"*: the host name or port is wrong, or a firewall blocks it. *"Could not save the report"*: choose a folder you can write to.
- **Entry point.** `src.tools.system.system_diagnostics.system_diagnostics_gui.SystemDiagnosticsGUI` · Functional (read-only checks; GPU needs nvidia-smi)

## System Cleanup (`system-cleanup`)

- **Purpose.** Remove temporary files to free disk space. It builds on the diagnostics framework.
- **Inputs.** A confirmation. The safety manager limits which locations can be touched.
- **Outputs.** Deleted temporary files, plus a count of files removed and the space freed.
- **Dependencies.** None beyond PyQt5. The Windows-specific cleaners run only on Windows.
- **Safety notes.** **Deletes files**, but only in temporary locations approved by the safety manager, and a confirmation dialog appears first. Close other applications before cleaning so their temporary files are not in use.
- **Common errors.** *"Temporary files cleanup tool is not available"*: the cleanup engine failed to load, so check the log.
- **Entry point.** `src.tools.system.system_cleanup.system_cleanup.SystemCleanupGUI` · Functional (temporary files)

## Software Maintenance (`software-maintenance`)

- **Purpose.** List installed software, check for updates, update and uninstall, and look at a package's details. It uses the platform's package manager: `apt` on Debian and Ubuntu, `brew` on macOS, `winget` or `choco` on Windows.
- **Inputs.** Software you tick in the updater list or select (Ctrl/Shift for several) in the removal list.
- **Outputs.**
  - **Analyze Selected** shows, for each selected package, its version, source (package manager), size, install location, maintainer/homepage and installed-file count where the package manager provides them, and the exact command that **Uninstall Selected** would run. With `apt` the size is dpkg's *Installed-Size*; with `brew` the size is measured in the package's prefix; otherwise the size is shown as unknown. Only read-only query commands (`dpkg-query`, `brew --prefix`) are run.
  - Updates or removals, with the progress in the Logs tab.
  - **Export Logs** saves the Logs tab text to a file you choose.
  - File > Export: a CSV of the software list (name, version, update available). File > Save: a plain-text maintenance report (installed software and available updates). The report stays plain text; the CSV export is the software list.
  - **Settings**: **Save Settings** stores *create restore points*, *back up before removal* and *auto-clean leftovers* in the update and uninstall engines' own preference store, so they apply to the next update or uninstall (the window also opens with the saved values). **Export Settings…** writes them to a JSON settings file and **Import Settings…** (also File > Import) reads one, validates it (format, version, known keys, true/false values) and saves it; an invalid file changes nothing. Automatic update checks, check interval, security auto-install, deep scan, backup retention and maximum backup size are shown disabled because nothing acts on them yet.
- **Dependencies.** The package-manager command-line tools must be installed and on `PATH`.
- **Safety notes.**
  - **Updating or uninstalling changes your system.** Before anything runs, a confirmation lists every exact command (for example `sudo -n apt-get remove -y vim` or `brew uninstall git`), plus any package that is skipped because no safe command exists. The engines refuse to run any command whose exact text was not confirmed.
  - `apt` commands use `sudo -n`: sudo never waits for a password in the background. If a password is needed, the command fails and the log shows the command to run yourself in a terminal (for example `sudo apt-get remove -y vim`). `-y` is only passed after you confirmed the command that contains it. Updates use `apt-get install --only-upgrade -y <package>`, which upgrades only that package.
  - **Check Updates** never runs `sudo`: with `apt` it reads the package lists from the last `sudo apt update` you ran.
  - Package names that could be read as options or contain spaces are refused. Software without a package manager entry is removed by its registered uninstaller (Windows) or, if there is none, by deleting its install folder; both are listed in the confirmation.
  - Restore points are created only on Windows.
- **Current state.** Partial. Scan, update check, update, uninstall, analysis, exports, settings and log export work. **Print** only shows a message, and the log level filter does not filter.
- **Common errors.** *"Could not scan for software"*: the package manager is missing or needs elevated rights. *"No software selected for removal."* *"No update is known for the selected software. Run Check Updates first…"* *"Administrator rights are needed and sudo asked for a password…"* in the log. *"Nothing was imported from …"* for an invalid settings file.
- **Entry point.** `src.tools.system.software_maintenance.gui.maintenance_hub.SoftwareMaintenanceHub` (commands in `software_maintenance.core.package_commands`, settings in `software_maintenance.settings`) · Partial (print and log filter)

## Storage Monitor (`storage-monitor`)

The aliases *Drive Monitor* and *Disk Activity Monitor* also open this tool.

- **Purpose.** A floating, resizable window that shows live capacity and activity for a chosen drive or path. It has an optional "always on top" mode and an on-demand throughput benchmark.
- **Inputs.** A drive or folder to watch.
- **Outputs.** Live snapshots and benchmark results.
- **Dependencies.** None beyond PyQt5.
- **Safety notes.** Snapshots are read-only. The **benchmark writes a temporary 128 MB file** (named `.rfu-benchmark-*`) into the chosen folder and deletes it afterwards. It refuses to run when there is not enough free space.
- **Common errors.** *"Probe failed"* or *"No snapshot"*: the drive was removed or became unreachable.
- **Entry point.** `src.tools.system.storage_monitor.gui.StorageMonitorWindow` · Functional

## System Information (`system-information`)

The aliases *System Info* and *system-info* also open this tool.

- **Purpose.** A read-only snapshot of the machine in five tabs:
  - **System:** OS, version, architecture, hostname, Python version, boot time and uptime.
  - **Hardware:** CPU cores, frequency and usage; RAM and swap.
  - **Storage:** each mounted partition with file system, total, used and free space.
  - **Network:** IPv4 and MAC addresses per interface.
  - **Top Processes:** up to 10 processes with their CPU and memory share.
- **Inputs.** None. **Refresh** reloads; **Auto Refresh (5s)** toggles a 5-second reload.
- **Outputs.** The tabs, and **Export Info**, which opens a save dialog. The suggested name is `system_info_<date>_<time>.txt`, in your home folder on the first export and then in the folder you last exported to during the session. Cancelling writes nothing. A name without an extension gets `.txt`. On success, the status bar and a notification show the actual path written.
- **Dependencies.** **`psutil` is required.** Without it, the tool is reported unavailable.
- **Safety notes.** Read-only. The export contains your hostname and network addresses, so check it before sharing. Each refresh samples CPU for one second in the background.
- **Common errors.**
  - If the export cannot be written (for example, the folder is read-only or no longer exists), a dialog shows the path and the operating-system reason, such as *"Permission denied"*, and the status bar shows *"Export failed: …"*.
  - Process CPU figures come from a single sample and are usually 0.0, so the list is not a reliable "top CPU" ranking. IPv6 addresses are listed on Windows only.
  - A partition you cannot read shows *"Permission denied"*.
- **Entry point.** `src.tools.system.simple_system_info.SimpleSystemInfoGUI` · Functional
