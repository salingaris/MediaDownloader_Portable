from __future__ import annotations

import os
import shlex
import sys
import threading
import traceback
from pathlib import Path

import customtkinter as ctk

from launcher import LauncherWindow
from setup_app import (
    build_portable_app,
    check_build_health,
    is_linux,
    is_windows,
)

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class UniversalManagerApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Universal Media Downloader - Platform Manager")
        self.geometry("860x620")
        self.minsize(760, 520)

        self.project_root = Path(__file__).resolve().parent.parent
        self.is_building = False
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        header = ctk.CTkLabel(
            self,
            text="Universal Media Downloader - Platform Manager",
            font=ctk.CTkFont(size=20, weight="bold"),
        )
        header.grid(row=0, column=0, padx=20, pady=(16, 4), sticky="w")

        info = ctk.CTkLabel(
            self,
            text=f"Root: {self.project_root}",
            text_color="#9da7b3",
            font=ctk.CTkFont(size=12),
        )
        info.grid(row=1, column=0, padx=20, pady=(0, 12), sticky="w")

        controls = ctk.CTkFrame(self)
        controls.grid(row=2, column=0, padx=20, pady=(0, 12), sticky="ew")
        controls.grid_columnconfigure((0, 1, 2), weight=1)

        self.win_btn = ctk.CTkButton(
            controls,
            text="Windows",
            state="normal" if is_windows() else "disabled",
            command=lambda: self.start_platform_flow("Windows"),
        )
        self.win_btn.grid(row=0, column=0, padx=10, pady=12, sticky="ew")

        self.lin_btn = ctk.CTkButton(
            controls,
            text="Linux",
            state="normal" if is_linux() else "disabled",
            command=lambda: self.start_platform_flow("Linux"),
        )
        self.lin_btn.grid(row=0, column=1, padx=10, pady=12, sticky="ew")

        self.force_rebuild_var = ctk.BooleanVar(value=False)
        self.force_cb = ctk.CTkCheckBox(
            controls,
            text="Force clean rebuild before opening Launcher",
            variable=self.force_rebuild_var,
        )
        self.force_cb.grid(row=0, column=2, padx=10, pady=12, sticky="w")

        self.log_box = ctk.CTkTextbox(self, font=ctk.CTkFont(family="Consolas", size=12))
        self.log_box.grid(row=3, column=0, padx=20, pady=(0, 16), sticky="nsew")
        self.log_box.configure(state="disabled")

        healthy, msg = check_build_health()
        self.append_log(f"Ready. {msg}")
        if not healthy:
            self.append_log("Build missing or incomplete. Click your OS button to open the Launcher.")

    def append_log(self, message: str) -> None:
        def _write() -> None:
            self.log_box.configure(state="normal")
            self.log_box.insert("end", message + "\n")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")

        self.after(0, _write)

    def log_cmd(self, cmd: list[str] | str, cwd: str | Path | None = None) -> None:
        if isinstance(cmd, list):
            rendered = " ".join(shlex.quote(str(part)) for part in cmd)
        else:
            rendered = str(cmd)
        where = f" (cwd={cwd})" if cwd is not None else ""
        self.append_log(f"[CMD]{where} {rendered}")

    def _set_buttons(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        if is_windows():
            self.win_btn.configure(state=state)
        if is_linux():
            self.lin_btn.configure(state=state)

    def start_platform_flow(self, target_os: str) -> None:
        if self.is_building:
            return
        self.is_building = True
        self._set_buttons(False)
        force = self.force_rebuild_var.get()

        def worker() -> None:
            try:
                healthy, reason = check_build_health()
                if force or not healthy:
                    reason_text = "Auto-rebuild triggered" if not healthy else "Force rebuild requested"
                    self.append_log(f"{reason_text} ({reason}). Building portable app...")
                    build_portable_app(force=force, log_callback=self.append_log)
                else:
                    self.append_log("Existing build verified healthy. Opening Launcher...")
                self.after(0, self.open_launcher)
            except Exception as exc:
                self.append_log(f"[ERROR] {exc}")
                self.append_log(traceback.format_exc())
            finally:
                self.is_building = False
                self.after(0, lambda: self._set_buttons(True))

        threading.Thread(target=worker, daemon=True).start()

    def open_launcher(self) -> None:
        self.withdraw()
        launcher = LauncherWindow(
            on_rebuild_requested=lambda: self.request_rebuild(force=True),
        )
        launcher.grab_set()

    def request_rebuild(self, force: bool = False) -> None:
        self.force_rebuild_var.set(force)
        self.deiconify()
        self._set_buttons(True)
        self.append_log("Rebuild requested from Launcher. Click your OS button to rebuild.")


if __name__ == "__main__":
    app = UniversalManagerApp()
    app.mainloop()