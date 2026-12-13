"""Read a provider key only from a private checkout file or its legacy location."""

import os
from pathlib import Path
import stat

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path.home() / ".config" / "sports-ml"
FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK


def _check(info):
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1
            or not 0 < info.st_size <= 512):
        raise PermissionError("Unsafe credential file")


def _file(path, *, local, check_only):
    # Anchor the open to a verified directory and never follow a substituted final link.
    directory = os.open(path.parent, FLAGS | os.O_DIRECTORY)
    try:
        parent = os.fstat(directory)
        if (parent.st_uid != os.getuid() or parent.st_mode & 0o022
                or (local and stat.S_IMODE(parent.st_mode) != 0o700)):
            raise PermissionError("Unsafe credential directory")
        info = os.stat(path.name, dir_fd=directory, follow_symlinks=False)
        _check(info)
        if check_only:
            return True
        try:
            fd = os.open(path.name, FLAGS, dir_fd=directory)
        except FileNotFoundError:
            raise PermissionError("Changed credential file") from None
        with os.fdopen(fd, "rb") as stream:
            current = os.fstat(fd)
            _check(current)
            if not os.path.samestat(info, current):
                raise PermissionError("Changed credential file")
            raw = stream.read(513)
            if len(raw) != current.st_size:
                raise PermissionError("Changed credential length")
            return raw.decode("ascii").strip()
    finally:
        os.close(directory)


def file_key(provider, fallback=None, *, check_only=False):
    if provider not in {"odds", "baseball", "fastball", "sportsapi"}:
        raise ValueError("Unknown credential provider")
    name = provider + "-api-key"
    try:
        return _file(ROOT / ".secrets" / name, local=True, check_only=check_only)
    except FileNotFoundError:
        # Unsafe, malformed or inaccessible local entries must never switch accounts.
        legacy = fallback or CONFIG / name
        if legacy.parent.resolve().is_relative_to(ROOT):
            raise PermissionError("Invalid credential fallback")
        return _file(legacy, local=False, check_only=check_only)


def present(provider):
    """Status checks inspect metadata only."""
    try:
        return file_key(provider, check_only=True)
    except (OSError, ValueError, RuntimeError):
        return False
