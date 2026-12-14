from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import customtkinter as ctk

from setup_app import (
    ROOT_DIR,
    check_build_health,
    get_executable_path,
    is_linux,
)

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


def resolve_runnable_binary(exe_path: Path) -> tuple[Path, Path | None]:
    """
    If on Linux and UMD_NOEXEC_TMP is set (or direct execution fails due to noexec),
    copies the binary to UMD_NOEXEC_TMP and runs it from there so USB noexec mounts still work.
    """
    noexec_dir = os.environ.get("UMD_NOEXEC_TMP")
    if is_linux() and noexec_dir:
        staged_dir = Path(noexec_dir)
        staged_dir.mkdir(parents=True, exist_ok=True)
        staged_exe = staged_dir / exe_path.name
        shutil.copy2(exe_path, staged_exe)
        os.chmod(staged_exe, 0o755)
        return staged_exe, staged_dir
    return exe_path, None


class LauncherWindow(ctk.CTk):
    def __init__(self, on_rebuild_requested=None) -> None:
        super().__init__()
        self.on_rebuild_requested = on_rebuild_requested
        self.title("Universal Media Downloader — Portable Launcher")
        self.geometry("560x300")
        self.resizable(False, False)

        self.grid_columnconfigure(0, weight=1)

        title = ctk.CTkLabel(
            self,
            text="Universal Media Downloader",
            font=ctk.CTkFont(size=22, weight="bold"),
        )
        title.grid(row=0, column=0, padx=24, pady=(24, 6))

        healthy, status_msg = check_build_health()
        badge_color = "#2ea043" if healthy else "#f85149"
        self.status_label = ctk.CTkLabel(
            self,
            text=f"Build Status: {status_msg}",
            text_color=badge_color,
            wraplength=500,
            font=ctk.CTkFont(size=12),
        )
        self.status_label.grid(row=1, column=0, padx=24, pady=(0, 18))

        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.grid(row=2, column=0, padx=24, pady=8)

        self.launch_btn = ctk.CTkButton(
            btn_frame,
            text="Launch Downloader",
            width=210,
            height=42,
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self.launch_downloader,
            state="normal" if healthy else "disabled",
        )
        self.launch_btn.grid(row=0, column=0, padx=8)

        self.open_dl_btn = ctk.CTkButton(
            btn_frame,
            text="Open Downloads Folder",
            width=180,
            height=42,
            fg_color="#2b3137",
            hover_color="#3b424a",
            command=self.open_downloads,
        )
        self.open_dl_btn.grid(row=0, column=1, padx=8)

        self.rebuild_btn = ctk.CTkButton(
            self,
            text="Rebuild Binary",
            width=150,
            height=32,
            fg_color="transparent",
            border_width=1,
            command=self.trigger_rebuild,
        )
        self.rebuild_btn.grid(row=3, column=0, pady=(18, 6))

    def launch_downloader(self) -> None:
        exe_path = get_executable_path()
        run_path, _ = resolve_runnable_binary(exe_path)
        env = os.environ.copy()
        env["UMD_PORTABLE_ROOT"] = str(ROOT_DIR)
        subprocess.Popen([str(run_path)], cwd=str(ROOT_DIR), env=env)
        self.destroy()

    def open_downloads(self) -> None:
        dl_dir = ROOT_DIR / "Downloads"
        dl_dir.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            os.startfile(str(dl_dir))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(dl_dir)])
        else:
            subprocess.Popen(["xdg-open", str(dl_dir)])

    def trigger_rebuild(self) -> None:
        self.destroy()
        if callable(self.on_rebuild_requested):
            self.on_rebuild_requested()


if __name__ == "__main__":
    app = LauncherWindow()
    app.mainloop()