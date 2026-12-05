# Changelog

## [0.4.1] - 2026-12-05
<!-- cyinstaller: severity=recommended -->

- Default embedded Code Mode and on-demand AI/manual documentation in Windows and Linux packages.
- Use the portable asyncio loop for consistent packaged shutdown with idle MCP and HTTP connections.
- Synchronize the official CyInstaller 0.1.1 engine pins with the published distribution, preserving GitHub verification and existing data paths.
- In-process CyMCPSDK 0.8.0 gateway: all 27 operations with searchable categories and deferred schemas, native paginated result grep, configurable lazy documentation, and embedded Code Mode.
- Preserve the original MCP mode without a native dependency; retain schemas, local transport restrictions, cancellation and session-owned results.
- Add shared application-owned CyInsight captures with static, payload-free trace labels, native packaging and integration tests.

## [0.4.0] - 2026-11-29
<!-- cyinstaller: severity=recommended -->

### Added
- Native Linux x64 offline installer, Debian package and autonomous portable edition alongside Windows x64 setup and portable packages.
- Complete English/French offline CyDoc manual, contextual Help and F1 navigation.
- Windows notification icon with Open and Quit commands and save-aware shutdown.
- Notebook cell library, transfer tracking, authenticated CyEIP bridge and runtime observability.

### Changed
- Keep installer destinations based on the real product name, with custom folder selection; refresh packaging without changing application binaries.
- Adopt explicit GitHub verification using HTTPS and SHA-256 with the current CyInstaller 0.1.0 engine, without publisher signing keys.
- Pin and verify native engine hashes before packaging; build and publish all distributions locally.
- Preserve installation data paths and portable UserData across updates and rollback.
- Document explicit reinstallation for signed 0.3.x previews; ordinary updates keep their existing trust policy.

### Fixed
- Allow a bounded Windows tray cold start and cancel late icon creation if startup is aborted.
- Keep Google Drive authorization through final credential propagation to the Colab VM.
- Complete shutdown with idle HTTP/MCP connections after saving pending notebook edits.
- Handle cold kernel startup, cancellation ownership and modern stateless MCP clients.

The 0.3.x entries below describe local previews. The previous public release was 0.2.0.

## [0.3.4] - 2026-11-28
<!-- cyinstaller: severity=recommended -->

### Fixed
- Bound network draining to five seconds after editor saves, so lingering HTTP/SSE connections cannot keep the process and tray alive indefinitely.
- Stop background polling before server shutdown and refuse new writes once closure is accepted.
- Show “Fermeture en cours…” in the Windows tray and disable reopening the interface during shutdown.

## [0.3.3] - 2026-11-28
<!-- cyinstaller: severity=recommended -->

### Fixed
- Keep the original Google Drive authorization challenge through consent and credential propagation.
- Send approved credentials to the Colab VM instead of repeatedly restarting authorization until timeout.
- Confirm Drive consent when its popup closes, with a manual confirmation button as a fallback.
- Show propagation progress and actionable failures without exposing Google's response body.

## [0.3.2] - 2026-11-28
<!-- cyinstaller: severity=recommended -->

### Added
- Windows notification-area icon showing that CyColabConnect is running.
- Open-interface and Quit commands, with mouse and keyboard activation.
- Application icons for Windows executables and notification-area recovery after Explorer restarts.

### Changed
- Quit uses the same save-aware shutdown as updates and refuses closure during active work.
- Notify Windows users when shutdown is refused, including when the browser is closed.
- Document how to reopen the interface and quit in both English and French.

## [0.3.1] - 2026-11-28
<!-- cyinstaller: severity=recommended -->

### Added
- Standalone Linux x64 binaries and CyInstaller offline setup.
- Autonomous Windows and Linux portable editions with local data and update engines.
- Complete English/French offline manual using CyDoc 0.2.0, contextual Help and F1.

### Changed
- Added task-based tutorials, troubleshooting, accessible diagrams and resource-graph explanations.
- Preserved existing documentation links and anchors and separated assistant instructions.
- Save pending editor changes before Linux update shutdown.
- Allow cold kernels more time to establish their websocket connection.
- Keep cancellation ownership until the kernel acknowledges the execution request.
- Avoid phantom MCP sessions with modern stateless HTTP clients.
- Update frontend dependencies within their supported version ranges.

## [0.3.0] - 2026-11-27
<!-- cyinstaller: severity=recommended -->

### Added
- Standalone Windows application installed and updated by CyInstaller.
- Authenticated local CyEIP bridge for Colab notebooks, code, shell, runtimes and files.
- C++ CyEIP client contracts and integration example.

### Changed
- Replaced the GitHub ZIP updater with the installed CyInstaller engine.
- Preserved existing account, notebook and runtime settings in ~/.colabconnect.

## [0.2.0] - 2026-11-27
<!-- cyinstaller: severity=optional -->

### Added
- Local Colab notebooks, Google authentication, runtime management, MCP and file transfers.
