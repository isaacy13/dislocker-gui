"""Build dislocker argv without putting secrets on the command line."""

from __future__ import annotations

from dislocker_gui.models import MountRequest, UnlockMethod


def build_dislocker_argv(
    dislocker_bin: str,
    req: MountRequest,
    fuse_mount: str,
) -> tuple[list[str], str | None]:
    """
    Return (argv, stdin_data).

    For password/recovery unlock, the secret is supplied on stdin and the
    corresponding flag is passed without an inline value so it does not appear
    in ``ps`` output.
    """
    argv = [dislocker_bin, "-V", req.volume]
    if req.readonly:
        argv.append("-r")

    stdin: str | None = None
    if req.method == UnlockMethod.USER_PASSWORD:
        argv.append("-u")
        stdin = req.secret if req.secret.endswith("\n") else req.secret + "\n"
    elif req.method == UnlockMethod.RECOVERY_PASSWORD:
        argv.append("-p")
        # Normalize spaces; recovery keys are often written with dashes/spaces.
        secret = req.secret.replace(" ", "").strip()
        stdin = secret if secret.endswith("\n") else secret + "\n"
    elif req.method == UnlockMethod.BEK_FILE:
        from dislocker_gui.safety import assert_safe_bek_file

        bek = assert_safe_bek_file(req.secret)
        argv.extend(["-f", str(bek)])
    else:
        raise ValueError(f"Unsupported unlock method: {req.method}")

    argv.extend(["--", fuse_mount])
    return argv, stdin


def assert_safe_device(device: str, *, platform: str) -> None:
    """Reject device paths that do not look like local block devices."""
    import re

    if platform == "darwin":
        pattern = r"^/dev/disk\d+(s\d+)?$"
    else:
        # Removable/physical block devices only — no loop/dm (too easy to abuse).
        pattern = (
            r"^/dev/"
            r"(sd[a-z]+\d*|nvme\d+n\d+(p\d+)?|vd[a-z]+\d*|xvd[a-z]+\d*|"
            r"mmcblk\d+(p\d+)?)$"
        )
    if not re.fullmatch(pattern, device):
        raise ValueError(f"Refusing unsafe device path: {device}")


def assert_safe_volume_label(label: str) -> str:
    """Allow only simple volume labels suitable for /Volumes names."""
    import re

    cleaned = label.strip() or "BitLocker"
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,32}", cleaned):
        raise ValueError("Volume label must be 1-32 chars of [A-Za-z0-9._-]")
    return cleaned
