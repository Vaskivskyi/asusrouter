"""Bump version tool for AsusRouter."""

from __future__ import annotations

from pathlib import Path
import re
import shutil
import subprocess
import sys


def update_const_py(
    const_path: Path, major: int, minor: int, patch: str
) -> None:
    """Update the const.py file with the new version."""

    text = const_path.read_text(encoding="utf-8")
    orig_text = text
    text, n1 = re.subn(
        r"MAJOR_VERSION: Final\[int\] = \d+",
        f"MAJOR_VERSION: Final[int] = {major}",
        text,
    )
    text, n2 = re.subn(
        r"MINOR_VERSION: Final\[int\] = \d+",
        f"MINOR_VERSION: Final[int] = {minor}",
        text,
    )
    text, n3 = re.subn(
        r'PATCH_VERSION: Final\[str\] = "[^"]+"',
        f'PATCH_VERSION: Final[str] = "{patch}"',
        text,
    )

    if text != orig_text:
        const_path.write_text(text, encoding="utf-8")


def update_pyproject(
    pyproject_path: Path, major: int, minor: int, patch: str
) -> None:
    """Update the pyproject.toml file with the new version."""

    text = pyproject_path.read_text(encoding="utf-8")
    orig_text = text
    text, n = re.subn(
        r'^(\s*version\s*=\s*)"[0-9a-zA-Z\.\-]+"',
        rf'\1"{major}.{minor}.{patch}"',
        text,
        flags=re.MULTILINE,
    )
    if n == 0:
        print("Warning: version field not found in pyproject.toml.")
    if text != orig_text:
        pyproject_path.write_text(text, encoding="utf-8")


def sync_uv_lock() -> None:
    """Sync uv.lock file after version bump."""

    uv_path = shutil.which("uv")
    if uv_path is None:
        print("Error: uv executable not found in PATH.")
        sys.exit(1)
    try:
        subprocess.run([uv_path, "lock"], check=True)
    except subprocess.CalledProcessError as e:
        print(f"Failed to sync uv.lock: {e}")
        sys.exit(1)
    print("uv.lock synced successfully.")


def main() -> None:
    """Bump version."""

    # PATCH keeps any PEP 440 suffix: 2.0.0b0 -> 2, 0, "0b0"
    args = sys.argv[1:]
    match = (
        re.fullmatch(r"(\d+)\.(\d+)\.(\d+\S*)", args[0])
        if len(args) == 1
        else None
    )
    if match is None:
        print("Usage: python scripts/bump_version.py <VERSION>")
        print("Example: python scripts/bump_version.py 2.0.0b0")
        sys.exit(1)

    major, minor, patch = match.groups()

    root = Path(__file__).parent.parent
    const_py = root / "asusrouter" / "const.py"
    pyproject = root / "pyproject.toml"
    update_const_py(const_py, int(major), int(minor), patch)
    update_pyproject(pyproject, int(major), int(minor), patch)
    print(f"Bumped version to {major}.{minor}.{patch}")

    sync_uv_lock()


if __name__ == "__main__":
    main()
