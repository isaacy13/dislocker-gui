# iOS port feasibility: dislocker + dislocker-gui

**Verdict:** A faithful port of **dislocker-gui** (or desktop dislocker’s plug-in USB BitLocker workflow) to App Store iOS/iPadOS is **not practically feasible**. BitLocker *cryptography* from libdislocker could be reused in a native app, but iOS does not expose the raw block-device access that dislocker needs to unlock real BitLocker volumes on USB drives.

**Companion twist (USB on phone, mount on nearby laptop):** sharing *files* over Wi‑Fi only works after iOS can already see a clear filesystem—so it fails for BitLocker. Streaming *raw blocks* to the laptop so dislocker runs there is elegant in theory but still needs that same raw USB access on iOS. The workable companion is the inverse: keep the stick on the laptop and use the phone as a remote UI.

There are still no known App Store apps that unlock BitLocker USB sticks on iPhone/iPad. That gap is explained by platform constraints, not missing GUI work.

---

## What this project actually is

`dislocker-gui` is a **Python + PySide6 orchestrator**. It does **not** implement BitLocker crypto. On Linux/macOS it:

1. Enumerates block devices (`lsblk` / diskutil / on-disk `-FVE-FS-` probes)
2. Invokes installed `dislocker` / `dislocker-fuse`
3. Mounts the resulting cleartext virtual NTFS/FAT via loop/`hdiutil` + helpers
4. Tracks the session and tears down FUSE → raw → filesystem layers on **Safely Eject**

Desktop dependencies that have **no iOS equivalents**:

| Desktop piece | Role | iOS reality |
|---------------|------|-------------|
| `/dev/disk*`, `lsblk` | Raw partition I/O | Sandbox: no public raw block API |
| FUSE / macFUSE | Present decrypted volume as a file | No FUSE on iOS |
| `mount` / `ntfs-3g` / `hdiutil` | Mount cleartext FS for Finder/Files | System mounts only known FS types it understands |
| `sudo` / `pkexec` | Privileged open of removable disks | No arbitrary privilege escalation for App Store apps |
| PySide6 desktop GUI | Qt window | Would need a full native SwiftUI/UIKit rewrite anyway |

So “port the GUI” alone cannot deliver the product. Any iOS effort would be a **new native app** that reuses (at most) **libdislocker’s crypto library**, not this Python wrapper.

---

## How dislocker works (relevant split)

Upstream [dislocker](https://github.com/Aorimn/dislocker) is roughly:

1. **libdislocker** — userspace BitLocker metadata + AES (CBC/XTS, Elephant, etc.); unlock with password / recovery key / BEK
2. **Frontends**
   - `dislocker-fuse` — FUSE virtual file (`dislocker-file`) that decrypts sectors on the fly
   - `dislocker-file` — decrypt whole volume to a flat image (impractical for large drives on phones)

The crypto and volume-header logic are portable C. The **delivery mechanism** (FUSE + host mount of NTFS/FAT) is not.

---

## What happens when you plug a BitLocker USB into iPhone/iPad

1. Hardware USB mass storage is handled by the **system**.
2. iOS/iPadOS mounts FAT/exFAT/APFS (and related) volumes into Files.
3. A BitLocker volume is **not** a format the system can unlock. There is no password prompt (unlike Windows BitLocker To Go).
4. The drive typically appears **unusable / unrecognized** in Files.
5. Third-party apps only get filesystem URLs via document picker / security-scoped access to volumes the **system already mounted**. They never receive a raw `/dev/rdisk`-style handle to the encrypted partition.

Comparable precedent: [Disk Decipher](https://disk-decipher.app/faq/) (VeraCrypt/LUKS/DMG on iOS) documents the same wall for **full-disk encrypted USB**:

> “On iOS, Apple just doesn’t allow an app that kind of USB access (raw disk device).”

Their workaround is a **file container** on a normal exFAT stick—not unlocking the whole disk. BitLocker To Go *is* whole-volume encryption, so it hits that wall directly.

---

## Feasibility by approach

### A. Port dislocker-gui as-is (Python/Qt + shell to dislocker)

**Feasibility: None** for App Store iOS.

- No system Python/Qt runtime for this architecture
- No FUSE, no `sudo`, no block-device enumeration APIs matching Linux/macOS
- Would require rewriting everything as a native app regardless

### B. Native app + ported libdislocker, in-app browser only (no system mount)

**Crypto: Feasible.** libdislocker (or a Swift rewrite of the same algorithms) can run in userspace.

**USB BitLocker volumes: Blocked** without raw sector I/O.

**Possible niche product:** open a **BitLocker volume *image*** (user copied a `dd`/`dislocker-file` image onto the device via Files/AirDrop/cloud), decrypt on the fly in-app, parse NTFS/FAT in userspace, show files inside the app (and optionally via File Provider). That mirrors Disk Decipher’s container model, not desktop dislocker-gui’s “plug USB → unlock → Finder.”

Cost drivers beyond crypto: userspace NTFS (and FAT) read/write, large-file I/O, memory pressure, and File Provider caching of decrypted content.

### C. File Provider extension as FUSE substitute

**Partial.** File Provider can expose a virtual hierarchy to Files **after** your app already has ciphertext bytes and can decrypt them.

It does **not** grant raw USB access. On iOS, File Provider domains for encrypted containers are typically **replicated** (decrypted copies cached on device)—a security and storage tradeoff Disk Decipher documents explicitly.

Useful as a UI layer for approach B; useless alone for approach “unlock the plugged-in BitLocker stick.”

### D. DriverKit / USBDriverKit DEXT (iPad, M-series+)

Apple DTS has stated that claiming a mass-storage device via USBDriverKit is **technically possible** but:

- You talk **raw USB**, not the system SCSI mass-storage stack
- You must implement **MSC + SCSI + filesystem** (and for BitLocker: decrypt + NTFS/FAT) yourself
- The DEXT **excludes** the system mass-storage driver for that device (access limited to your app)
- DriverKit USB entitlements are tied to **specific vendor IDs**—intended for **your** hardware, not “any SanDisk/Kingston BitLocker stick”
- DriverKit is **iPadOS (M1+)**, not iPhone
- Apple characterizes this as **enormous** work, only sensible for narrow hardware-owned cases

**Feasibility for a general-purpose BitLocker unlocker:** effectively **no** (entitlement + product-scope mismatch).  
**Feasibility for a vendor who ships BitLocker-encrypted branded drives + companion iPad app:** theoretically yes, with a multi-person systems/storage effort and Apple entitlement approval—not a port of this repo.

### E. Jailbreak / private IOKit

Raw USB via private entitlements has been demonstrated on jailbroken devices. Not App Store distributable; not a viable product path for dislocker-gui.

---

## Architecture comparison

```text
Desktop (today)
  USB → kernel MSC → /dev/diskN
       → dislocker-fuse (libdislocker decrypt)
       → cleartext virtual file
       → mount NTFS/FAT → Finder

iOS public APIs
  USB → system MSC only
       → mount if FS known (FAT/exFAT/…)
       → Files / document picker
       ✗ no app path to encrypted partition sectors

Hypothetical iPad DEXT (your VID only)
  USB → your DEXT (claim device)
       → userspace SCSI + BitLocker + NTFS
       → your app UI only
```

---

## What would *not* be the hard part

These are solvable engineering tasks if raw I/O existed:

- Porting / wrapping libdislocker (OpenSSL/mbedTLS/CommonCrypto for AES)
- Password / recovery-key / BEK UX
- SwiftUI shell replacing PySide6
- In-app file list after decrypt
- Optional File Provider for cross-app open

## What *is* the hard part (actually a platform gate)

- Obtaining **exclusive raw read/write of BitLocker partition sectors** on arbitrary removable USB devices under App Store policy
- Presenting a decrypted volume to the rest of the OS the way FUSE does on desktop

Without that gate opening (Apple API change, or a DEXT + owned hardware strategy), there is nothing useful for dislocker-gui’s core workflow to call on iOS.

---

## Companion idea: USB on iOS, “virtual mount” on a nearby laptop

Could the stick stay plugged into the phone/iPad while a laptop on the same Wi‑Fi mounts it (raw or decrypted)?

**Short answer:** File sharing from iOS to a laptop is easy for *normal* USB volumes. For **BitLocker**, the laptop cannot mount what the phone cannot read. Relaying encrypted *blocks* to the laptop (so dislocker runs on the laptop) still requires raw sector access on the iOS side—the same gate as a full native port. Inverting the setup (USB on the laptop, phone as remote UI) is the only companion pattern that is practical with today’s APIs.

### Variant F — File-level share (WebDAV/SMB/HTTP from iOS → laptop)

Apps already turn an iPhone/iPad into a LAN file server (WebDAV/SMB/browser). The laptop mounts that share in Finder/Explorer.

```text
USB → iOS system mounts clear FS → app serves files → Wi‑Fi → laptop
```

| Works when… | Fails when… |
|-------------|-------------|
| Stick is FAT/exFAT (or other FS iOS mounts) | Stick is BitLocker (system never mounts; app has no file tree to share) |

This does **not** unlock BitLocker. It only forwards files the OS already exposed.

### Variant G — Block-level relay (iOS → NBD/USB‑over‑IP → laptop dislocker)

Desktop precedent exists the other direction (e.g. macOS `nbdkit` exporting `/dev/diskN` to a Linux host that mounts NTFS). Hypothetical reverse:

```text
BitLocker USB → iPad claims raw MSC (DriverKit)
             → stream sectors over LAN (NBD / custom)
             → laptop /dev/nbd0
             → dislocker-fuse + mount (existing dislocker-gui)
```

**Why this is attractive if raw I/O existed:** the phone stays a thin bridge; crypto, NTFS, and the current GUI stay on the laptop. Wi‑Fi random I/O would be slower than local USB but usable for browsing/copy.

**Why it still fails for a general App Store product:** someone on the iPad must read/write arbitrary mass-storage sectors. Public iOS APIs do not; DriverKit is iPad/M-series, VID-scoped, and Apple discourages using it as a generic mass-storage grabber. Without that, there is nothing to put on the wire.

Ciphertext-on-the-LAN is not the hard problem; **getting ciphertext off the stick on iOS** is.

### Variant H — Invert placement (USB on laptop, iOS as remote control)

```text
BitLocker USB → laptop (dislocker-gui as today)
iPhone/iPad   → companion app over LAN/Bluetooth
              → enter password / tap Unlock / Safely Eject
              → optional: browse via SMB exported from the laptop mount
```

**Feasibility: Yes.** This is ordinary client/server UX around the existing desktop stack—no iOS raw USB, no FUSE on phone. It does **not** satisfy “physically connected to the iOS device,” but it is the companion architecture that actually works.

### Variant I — Hardware intermediary (Pi / USB Ethernet gadget / travel router)

Stick plugs into a small Linux box (or a branded bridge you ship); that box runs NBD or dislocker; phone is UI; laptop mounts the share. Feasible as a **hardware+software** product, not as “stock USB stick + stock iPhone.”

### Comparison

| Setup | Physical USB host | Who decrypts | Feasible on stock App Store iOS? |
|-------|-------------------|--------------|----------------------------------|
| F. File share phone → laptop | iOS | N/A (needs clear FS) | Yes for FAT/exFAT; **no for BitLocker** |
| G. Block relay phone → laptop | iOS | Laptop (dislocker) | **No** without DriverKit/raw I/O |
| H. Remote UI; USB on laptop | Laptop | Laptop | **Yes** |
| I. Pi/bridge in the middle | Bridge | Bridge or laptop | Yes as separate hardware product |

---

## Recommended conclusion for this project

| Goal | Feasible? |
|------|-----------|
| Ship “dislocker-gui for iPhone” that unlocks BitLocker USBs like Linux/macOS | **No** (platform) |
| Reuse this Python codebase on iOS | **No** |
| Port libdislocker crypto into a native iOS app for **volume image / container** workflows | **Yes**, niche; still needs NTFS/FAT userspace stack |
| iPad DriverKit unlocker for **vendor-owned** drives | **Theoretically**, large separate product; not a GUI port |
| USB on iOS + virtual mount on nearby laptop (BitLocker) | **No** for stock apps (same raw-I/O gate); file share only helps non-BitLocker volumes |
| USB on laptop + iOS companion remote UI | **Yes**; extends this project without fighting the sandbox |
| Wait for Apple/Microsoft native BitLocker To Go on iOS | Unknown; no public commitment; Files still has no unlock UI |

**Practical alternatives for users who need mobile access to BitLocker data today:** unlock on Windows/macOS/Linux (this app), copy clear files to iOS; or stop using BitLocker To Go for cross-platform removable media and use a container format (e.g. VeraCrypt file on exFAT) that apps like Disk Decipher can open—or cloud sync of cleartext/encrypted files designed for mobile. If the goal is “use the phone while traveling with a laptop nearby,” a **remote-control companion** for this desktop app is far more realistic than putting the USB on the phone.

---

## Sources (platform constraints)

- Apple DTS on USB storage + DriverKit mass-storage path: [developer.apple.com/forums/thread/758598](https://developer.apple.com/forums/thread/758598)
- DriverKit on iPad (not iPhone); USB/PCI/Audio: WWDC22 “Bring your driver to iPad with DriverKit”
- DriverKit USB entitlements tied to vendor IDs: [Requesting Entitlements for DriverKit](https://developer.apple.com/documentation/DriverKit/requesting-entitlements-for-driverkit-development)
- Disk Decipher FAQ — no raw USB full-disk encryption on iOS: [disk-decipher.app/faq](https://disk-decipher.app/faq/)
- Upstream dislocker (FUSE + library split): [github.com/Aorimn/dislocker](https://github.com/Aorimn/dislocker)
- Desktop NBD block-export pattern (macOS→Linux, not iOS): e.g. nbdkit + nbd-client workflows

*Document prepared as a research note for dislocker-gui; no iOS implementation is implied.*
