from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable

ROOT_DIR = Path(__file__).resolve().parent.parent
SOURCE_DIR = Path(__file__).resolve().parent
REQ_FILE = SOURCE_DIR / "requirements.txt"
DOWNLOADER_SCRIPT = SOURCE_DIR / "downloader.py"

WIN_BUILD_DIR = ROOT_DIR / "Windows"
LIN_BUILD_DIR = ROOT_DIR / "Linux"
WIN_VENV_DIR = SOURCE_DIR / ".venv_win"
LIN_VENV_DIR = SOURCE_DIR / ".venv_lin"

WIN_FFMPEG_ZIP_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"


def is_windows() -> bool:
    return platform.system().lower().startswith("win")


def is_linux() -> bool:
    return platform.system().lower() == "linux"


def get_target_dirs() -> tuple[Path, Path]:
    """Returns (build_output_dir, venv_dir) for the current OS."""
    if is_windows():
        return WIN_BUILD_DIR, WIN_VENV_DIR
    if is_linux():
        return LIN_BUILD_DIR, LIN_VENV_DIR
    raise RuntimeError(f"Unsupported operating system: {platform.system()}")


def get_venv_python(venv_dir: Path) -> Path:
    if is_windows():
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def _run(cmd: list[str], log: Callable[[str], None], cwd: Path | None = None) -> None:
    log(f"$ {' '.join(cmd)}")
    proc = subprocess.Popen(
        cmd,
        cwd=str(cwd) if cwd else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    assert proc.stdout is not None
    for line in proc.stdout:
        log(line.rstrip())
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"Command failed with exit code {rc}: {' '.join(cmd)}")


def ensure_linux_system_deps(log: Callable[[str], None]) -> None:
    """Checks/installs ffmpeg, python3-tk, and libpython on Linux via apt/dnf/pacman."""
    missing_bins = [b for b in ("ffmpeg", "ffprobe") if shutil.which(b) is None]
    tk_ok = True
    try:
        subprocess.run(
            [sys.executable, "-c", "import tkinter"],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except subprocess.CalledProcessError:
        tk_ok = False

    if not missing_bins and tk_ok:
        log("Linux system dependencies (ffmpeg, ffprobe, tkinter) are already available.")
        return

    log("Checking Linux package manager to install missing system dependencies...")
    if shutil.which("apt-get"):
        _run(["sudo", "apt-get", "update"], log)
        pkgs = ["ffmpeg", "python3-tk"]
        # Install matching libpython dev/runtime if available
        py_ver = f"{sys.version_info.major}.{sys.version_info.minor}"
        pkgs.append(f"libpython{py_ver}-dev")
        _run(["sudo", "apt-get", "install", "-y"] + pkgs, log)
    elif shutil.which("dnf"):
        _run(["sudo", "dnf", "install", "-y", "ffmpeg", "python3-tkinter", "python3-devel"], log)
    elif shutil.which("pacman"):
        _run(["sudo", "pacman", "-Syu", "--noconfirm", "ffmpeg", "tk"], log)
    else:
        log("Warning: No supported package manager (apt-get, dnf, pacman) found. Install ffmpeg and python3-tk manually.")


def ensure_venv(venv_dir: Path, log: Callable[[str], None]) -> Path:
    venv_py = get_venv_python(venv_dir)
    if not venv_py.exists():
        log(f"Creating virtual environment at {venv_dir}...")
        _run([sys.executable, "-m", "venv", str(venv_dir)], log)

    log("Upgrading pip and installing requirements...")
    _run([str(venv_py), "-m", "pip", "install", "--upgrade", "pip"], log)
    _run([str(venv_py), "-m", "pip", "install", "-r", str(REQ_FILE)], log)
    return venv_py


def bundle_ffmpeg(build_dir: Path, log: Callable[[str], None]) -> None:
    """Places ffmpeg and ffprobe inside <build_dir>/ffmpeg/."""
    ffmpeg_dir = build_dir / "ffmpeg"
    ffmpeg_dir.mkdir(parents=True, exist_ok=True)

    exe_ext = ".exe" if is_windows() else ""
    target_ffmpeg = ffmpeg_dir / f"ffmpeg{exe_ext}"
    target_ffprobe = ffmpeg_dir / f"ffprobe{exe_ext}"

    if target_ffmpeg.exists() and target_ffprobe.exists():
        log(f"FFmpeg binaries already bundled in {ffmpeg_dir}.")
        return

    sys_ffmpeg = shutil.which("ffmpeg")
    sys_ffprobe = shutil.which("ffprobe")
    if sys_ffmpeg and sys_ffprobe:
        log(f"Copying system FFmpeg from {sys_ffmpeg} and {sys_ffprobe}...")
        shutil.copy2(sys_ffmpeg, target_ffmpeg)
        shutil.copy2(sys_ffprobe, target_ffprobe)
        if not is_windows():
            os.chmod(target_ffmpeg, 0o755)
            os.chmod(target_ffprobe, 0o755)
        return

    if is_windows():
        tmp_zip = build_dir / "ffmpeg_release.zip"
        extract_tmp = build_dir / "_ffmpeg_tmp"
        log("Downloading Windows FFmpeg essentials archive...")
        urllib.request.urlretrieve(WIN_FFMPEG_ZIP_URL, tmp_zip)
        with zipfile.ZipFile(tmp_zip, "r") as zf:
            zf.extractall(extract_tmp)
        found_ffmpeg = next(extract_tmp.rglob("ffmpeg.exe"), None)
        found_ffprobe = next(extract_tmp.rglob("ffprobe.exe"), None)
        if not found_ffmpeg or not found_ffprobe:
            raise RuntimeError("Downloaded FFmpeg archive did not contain ffmpeg.exe and ffprobe.exe.")
        shutil.copy2(found_ffmpeg, target_ffmpeg)
        shutil.copy2(found_ffprobe, target_ffprobe)
        shutil.rmtree(extract_tmp, ignore_errors=True)
        tmp_zip.unlink(missing_ok=True)
        log(f"Bundled Windows FFmpeg into {ffmpeg_dir}.")
    else:
        raise RuntimeError("FFmpeg/FFprobe not found on system PATH and auto-download is only configured for Windows.")


def build_portable_app(force_clean: bool = False, log: Callable[[str], None] = print) -> Path:
    build_dir, venv_dir = get_target_dirs()

    if force_clean:
        log(f"Force clean rebuild requested: removing {build_dir}...")
        if build_dir.exists():
            shutil.rmtree(build_dir, ignore_errors=True)
        for stale in (ROOT_DIR / "build", ROOT_DIR / "dist", ROOT_DIR / "downloader.spec"):
            if stale.is_dir():
                shutil.rmtree(stale, ignore_errors=True)
            elif stale.exists():
                stale.unlink(missing_ok=True)

    if is_linux():
        ensure_linux_system_deps(log)

    venv_py = ensure_venv(venv_dir, log)
    build_dir.mkdir(parents=True, exist_ok=True)
    bundle_ffmpeg(build_dir, log)

    dist_path = build_dir
    work_path = build_dir / "_pyinstaller_work"
    spec_path = build_dir / "_pyinstaller_spec"

    pyinstaller_cmd = [
        str(venv_py),
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--onedir" if is_windows() else "--onefile",
        "--windowed",
        "--name",
        "downloader",
        "--distpath",
        str(dist_path),
        "--workpath",
        str(work_path),
        "--specpath",
        str(spec_path),
        "--collect-all",
        "customtkinter",
        "--collect-all",
        "yt_dlp",
        "--collect-all",
        "spotdl",
        str(DOWNLOADER_SCRIPT),
    ]

    log("Compiling portable executable with PyInstaller...")
    _run(pyinstaller_cmd, log, cwd=ROOT_DIR)

    shutil.rmtree(work_path, ignore_errors=True)
    shutil.rmtree(spec_path, ignore_errors=True)

    exe_path = get_executable_path()
    if not exe_path.exists():
        raise RuntimeError(f"Build finished but expected binary not found at: {exe_path}")

    if not is_windows():
        os.chmod(exe_path, 0o755)

    log(f"Build succeeded: {exe_path}")
    return exe_path


def get_executable_path() -> Path:
    if is_windows():
        return WIN_BUILD_DIR / "downloader" / "downloader.exe"
    if is_linux():
        return LIN_BUILD_DIR / "downloader"
    raise RuntimeError(f"Unsupported OS: {platform.system()}")


def check_build_health() -> tuple[bool, str]:
    """Verifies that the current platform's portable executable and FFmpeg exist."""
    try:
        exe_path = get_executable_path()
        build_dir, _ = get_target_dirs()
    except RuntimeError as exc:
        return False, str(exc)

    if not exe_path.exists() or exe_path.stat().st_size == 0:
        return False, f"Missing or empty executable: {exe_path}"

    ffmpeg_dir = build_dir / "ffmpeg"
    ext = ".exe" if is_windows() else ""
    if not (ffmpeg_dir / f"ffmpeg{ext}").exists():
        return False, f"Missing bundled ffmpeg in {ffmpeg_dir}"

    return True, f"Healthy build at {exe_path}"


if __name__ == "__main__":
    force = "--force" in sys.argv
    build_portable_app(force_clean=force, log=print)