0.2.2 — Force eject & IOMedia panic mitigation

- Safely Eject escalates soft → force unmount automatically when busy
  (`diskutil unmount force`, `umount -f`, `hdiutil detach -force`, Linux `umount -l`)
- Detect yanked/missing BitLocker devices and run emergency force teardown
  before macOS can hit the 60s `IOMediaBSDClient` busy-timeout kernel panic
- GUI polls for drive removal while mounted; eject failures offer Force Eject
- Treat hung unmount/detach commands as soft failures (no crash on timeout)
- Close processes holding the mount open before force unmount

0.2.1 — BitLocker detection & UI fixes

- Detect BitLocker via on-disk `-FVE-FS-` / To Go signatures (macOS whole disks + Microsoft Basic Data partitions, Linux unknown fstype)
- Prefer `/dev/rdisk*` reads on macOS; log when signature probes need sudo
- Pass user passwords via `DISLOCKER_PASSWORD`; wait for FUSE `dislocker-file`; stage under `~/Library/Caches` (no spaces)
- Make error dialogs/menus readable on dark macOS (light palette + explicit QMessageBox styles)
- Make “BitLocker only” filter always apply (no fallback to all disks)
- Restrict Unlock Mount to BitLocker volumes
- Brand header with app logo/name; sortable volume columns
- Fix clipped button/input text, invisible radio indicators, and misaligned table columns
- Add vertical splitter so the volumes list can be resized

0.2.0 — Security hardening & UX refresh

- Confine session mount paths before privileged unmount (blocks arbitrary umount)
- Align state directory (home-based) so elevated mounts match the GUI session
- Harden elevation request files (ownership/mode/O_NOFOLLOW) and osascript quoting
- Validate BEK paths; reject loop/dm device targets on Linux
- Propagate unmount failures instead of silently clearing session state
- Redesigned UI: clearer hierarchy, mounted status card, empty state, unlock helpers

0.1.0 — Initial release

- Cross-platform GUI (Linux + macOS) wrapping dislocker
- Unlock via password, recovery key, or BEK file
- Read-only mounts by default; session-tracked Safely Eject
- Mock mode for demos without BitLocker hardware
