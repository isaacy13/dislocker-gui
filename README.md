# dislocker-gui

Cross-platform desktop GUI for [dislocker](https://github.com/Aorimn/dislocker) — unlock and mount BitLocker volumes on **Linux** and **macOS** without memorizing multi-step CLI commands.

dislocker-gui does **not** reimplement BitLocker cryptography. It orchestrates an already-installed `dislocker` / `dislocker-fuse` toolchain, tracks the mount session, and tears everything down cleanly with **Safely Eject**.

## Features

- List disks/partitions with BitLocker detection (`lsblk` / on-disk `-FVE-FS-` probe) and filter
- Unlock with **password**, **recovery key**, or **`.bek` file**
- Platform-correct mount pipeline (Linux loop mount / macOS `hdiutil` + NTFS/FAT helpers)
- **Read-only by default** (write mode requires confirmation)
- Session recovery + ordered unmount (filesystem → raw disk → FUSE)
- Dependency banner with install hints
- `--mock` mode for demos without BitLocker hardware

## Requirements

### Both platforms

- Python 3.10+
- [dislocker](https://github.com/Aorimn/dislocker) (`dislocker` or `dislocker-fuse`)
- FUSE support

### Linux

```bash
# Debian / Ubuntu
sudo apt install dislocker fuse ntfs-3g policykit-1

# Fedora
sudo dnf install dislocker fuse ntfs-3g polkit
```

### macOS

1. Install **macFUSE** and approve the system extension if prompted.
2. Install dislocker (Homebrew community tap is common):

```bash
brew tap gromgit/homebrew-fuse
brew install gromgit/fuse/dislocker-mac
brew install gromgit/fuse/ntfs-3g-mac   # needed for NTFS on modern macOS
```

On macOS, launch with administrator rights so `/dev/disk*` can be opened:

```bash
sudo ./run.sh
```

## Install this app

```bash
git clone https://github.com/isaacy13/dislocker-gui.git
cd dislocker-gui
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

Or from a checkout without installing:

```bash
chmod +x run.sh
./run.sh
```

## Usage

1. Launch `dislocker-gui` (or `./run.sh`).
2. Confirm the dependency banner is green (or address the listed missing tools).
3. Select a BitLocker volume → choose unlock method → enter credential.
4. Click **Unlock Mount**.
5. Browse files; when finished click **Safely Eject**.

Always use **Safely Eject** in this app. Ejecting only from a file manager can leave the FUSE layer mounted and risks data loss.

On macOS, yanking a still-mounted USB BitLocker drive (especially ExFAT) can trigger a kernel panic (`IOMediaBSDClient` busy timeout). Safely Eject now force-escalates when a volume is busy, and the app watches for sudden disconnects to tear down the FUSE/`hdiutil` stack immediately.

### Mock / demo mode

```bash
./run.sh --mock
```

## Hardware checklist

After installing system dependencies, verify on a real BitLocker volume:

1. Dependency banner is green (or optional-only warnings)
2. Password unlock in **read-only** mode
3. Recovery key unlock
4. BEK file unlock (if you have a `.bek`)
5. **Safely Eject**, then replug and unlock again
6. Wrong password shows a clear error and lets you retry
7. Quit with a mounted volume prompts to Safely Eject

### Linux notes

- Prefer removable USB BitLocker drives for first tests
- `lsblk -f` should show `BitLocker` for encrypted partitions
- Graphical elevation uses `pkexec` when available

### macOS notes

- Launch with `sudo ./run.sh` (needed to open `/dev/disk*` and detect BitLocker signatures)
- Whole disks with no partition table are probed for `-FVE-FS-` and shown as BitLocker when matched
- NTFS volumes need `ntfs-3g`; FAT/ExFAT BitLocker To Go uses system mount helpers
- Approve macFUSE when prompted by macOS

## Elevation

Mounting typically needs root:

| Platform | Recommended |
|----------|-------------|
| Linux | `pkexec` prompt, or `sudo ./run.sh` |
| macOS | `sudo ./run.sh` (GUI apps often cannot open removable `/dev/disk*` under TCC otherwise) |

Passwords and recovery keys are fed to dislocker on **stdin** — they are not placed on the process command line.

Elevation request files are short-lived, mode `0600`, and validated before root reads them. Session mount paths are confined under the app staging directory (or `/Volumes/<label>` on macOS) so a tampered session file cannot direct root to unmount arbitrary paths.

## Development

```bash
pip install -e ".[dev]"
ruff check src tests
pytest
```

## Safety notes

- Default mounts are **read-only**. Writes go through to the underlying BitLocker volume.
- Always use **Safely Eject**. If eject fails, use **Force Eject** (kills holders + force flags).
- Do not yank USB drives while mounted — on macOS this can panic the kernel (`IOMediaBSDClient` busy timeout). If the drive is already gone, leave the app open so it can emergency-teardown.
- Never commit recovery keys or `.bek` files.

## License

MIT — see [LICENSE](LICENSE).

dislocker, FUSE, and ntfs-3g remain separate dependencies under their own licenses.
