from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
import traceback
from pathlib import Path
from typing import Any

import customtkinter as ctk
import yt_dlp

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

VIDEO_FORMATS = ["MP4", "MKV", "WEBM", "MOV", "AVI"]
VIDEO_QUALITIES = ["High", "Medium 720p", "Low"]
AUDIO_FORMATS = ["MP3", "OGG", "OPUS", "FLAC", "M4A", "WAV"]
AUDIO_BITRATES = ["320kbps", "192kbps", "128kbps"]

ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*m")


def strip_ansi(text: str) -> str:
    return ANSI_ESCAPE_RE.sub("", text).strip()


def get_portable_root() -> Path:
    env_root = os.environ.get("UMD_PORTABLE_ROOT")
    if env_root:
        return Path(env_root)
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        # Windows frozen exe lives in MediaDownloader_Portable/Windows/downloader/downloader.exe
        # Linux frozen binary lives in MediaDownloader_Portable/Linux/downloader
        if exe_dir.name == "downloader" and exe_dir.parent.name == "Windows":
            return exe_dir.parent.parent
        if exe_dir.name == "Windows":
            return exe_dir.parent
        if exe_dir.name == "Linux":
            return exe_dir.parent
        return exe_dir.parent
    return Path(__file__).resolve().parent.parent


def locate_ffmpeg(portable_root: Path) -> Path | None:
    ext = ".exe" if os.name == "nt" else ""
    candidates = [
        portable_root / "Windows" / "ffmpeg" / f"ffmpeg{ext}",
        portable_root / "Linux" / "ffmpeg" / f"ffmpeg{ext}",
        Path(sys.executable).resolve().parent / "ffmpeg" / f"ffmpeg{ext}",
    ]
    for c in candidates:
        if c.exists():
            return c
    found = shutil.which("ffmpeg")
    return Path(found) if found else None


def is_spotify_url(url: str) -> bool:
    u = url.strip().lower()
    return "open.spotify.com/" in u or u.startswith("spotify:")


def build_ytdlp_format_string(media_mode: str, video_quality: str) -> str:
    if media_mode == "Audio Only":
        return "bestaudio/best"
    if video_quality == "Medium 720p":
        return "bv*[height<=720]+ba/b[height<=720]/b"
    if video_quality == "Low":
        return "bv*[height<=480]+ba/b[height<=480]/b"
    return "bv*+ba/b"


class UniversalDownloaderApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Universal Media Downloader (Portable USB)")
        self.geometry("820x620")
        self.minsize(720, 540)

        self.portable_root = get_portable_root()
        self.downloads_dir = self.portable_root / "Downloads"
        self.downloads_dir.mkdir(parents=True, exist_ok=True)
        self.ffmpeg_path = locate_ffmpeg(self.portable_root)

        self.is_downloading = False

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(4, weight=1)

        # Title bar
        title_lbl = ctk.CTkLabel(
            self,
            text="Universal Media Downloader",
            font=ctk.CTkFont(size=22, weight="bold"),
        )
        title_lbl.grid(row=0, column=0, padx=20, pady=(16, 2), sticky="w")

        ff_status = str(self.ffmpeg_path) if self.ffmpeg_path else "Not found on PATH"
        sub_lbl = ctk.CTkLabel(
            self,
            text=f"Output Root: {self.downloads_dir}  |  FFmpeg: {ff_status}",
            text_color="#9da7b3",
            font=ctk.CTkFont(size=11),
        )
        sub_lbl.grid(row=1, column=0, padx=20, pady=(0, 12), sticky="w")

        # URL input card
        url_frame = ctk.CTkFrame(self)
        url_frame.grid(row=2, column=0, padx=20, pady=(0, 12), sticky="ew")
        url_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            url_frame,
            text="Media / Playlist / Spotify URL:",
            font=ctk.CTkFont(weight="bold"),
        ).grid(row=0, column=0, columnspan=2, padx=14, pady=(10, 4), sticky="w")

        self.url_entry = ctk.CTkEntry(
            url_frame,
            placeholder_text="Paste YouTube, TikTok, Instagram, SoundCloud, X, or Spotify URL...",
            height=36,
        )
        self.url_entry.grid(row=1, column=0, padx=(14, 8), pady=(0, 12), sticky="ew")

        self.dl_btn = ctk.CTkButton(
            url_frame,
            text="Download",
            width=130,
            height=36,
            font=ctk.CTkFont(weight="bold"),
            command=self.start_download,
        )
        self.dl_btn.grid(row=1, column=1, padx=(0, 14), pady=(0, 12))

        # Format & Quality controls card
        opts_frame = ctk.CTkFrame(self)
        opts_frame.grid(row=3, column=0, padx=20, pady=(0, 12), sticky="ew")
        opts_frame.grid_columnconfigure((0, 1, 2, 3), weight=1)

        ctk.CTkLabel(opts_frame, text="Mode").grid(row=0, column=0, padx=10, pady=(10, 2), sticky="w")
        self.mode_menu = ctk.CTkOptionMenu(
            opts_frame,
            values=["Video", "Audio Only"],
            command=self._on_mode_change,
        )
        self.mode_menu.set("Video")
        self.mode_menu.grid(row=1, column=0, padx=10, pady=(0, 12), sticky="ew")

        ctk.CTkLabel(opts_frame, text="Format").grid(row=0, column=1, padx=10, pady=(10, 2), sticky="w")
        self.format_menu = ctk.CTkOptionMenu(opts_frame, values=VIDEO_FORMATS)
        self.format_menu.set("MP4")
        self.format_menu.grid(row=1, column=1, padx=10, pady=(0, 12), sticky="ew")

        self.quality_lbl = ctk.CTkLabel(opts_frame, text="Video Quality")
        self.quality_lbl.grid(row=0, column=2, padx=10, pady=(10, 2), sticky="w")
        self.quality_menu = ctk.CTkOptionMenu(opts_frame, values=VIDEO_QUALITIES)
        self.quality_menu.set("High")
        self.quality_menu.grid(row=1, column=2, padx=10, pady=(0, 12), sticky="ew")

        self.bitrate_lbl = ctk.CTkLabel(opts_frame, text="Audio Bitrate")
        self.bitrate_lbl.grid(row=0, column=3, padx=10, pady=(10, 2), sticky="w")
        self.bitrate_menu = ctk.CTkOptionMenu(opts_frame, values=AUDIO_BITRATES)
        self.bitrate_menu.set("320kbps")
        self.bitrate_menu.grid(row=1, column=3, padx=10, pady=(0, 12), sticky="ew")
        self._on_mode_change("Video")

        # Console / log output
        self.log_box = ctk.CTkTextbox(self, font=ctk.CTkFont(family="Consolas", size=12))
        self.log_box.grid(row=4, column=0, padx=20, pady=(0, 10), sticky="nsew")
        self.log_box.configure(state="disabled")

        self.progress = ctk.CTkProgressBar(self)
        self.progress.grid(row=5, column=0, padx=20, pady=(0, 16), sticky="ew")
        self.progress.set(0)

    def _on_mode_change(self, mode: str) -> None:
        if mode == "Audio Only":
            self.format_menu.configure(values=AUDIO_FORMATS)
            self.format_menu.set("MP3")
            self.quality_menu.configure(state="disabled")
            self.bitrate_menu.configure(state="normal")
        else:
            self.format_menu.configure(values=VIDEO_FORMATS)
            self.format_menu.set("MP4")
            self.quality_menu.configure(state="normal")
            self.bitrate_menu.configure(state="disabled")

    def log(self, text: str) -> None:
        clean = strip_ansi(text)
        if not clean:
            return

        def _append() -> None:
            self.log_box.configure(state="normal")
            self.log_box.insert("end", clean + "\n")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")

        self.after(0, _append)

    def start_download(self) -> None:
        if self.is_downloading:
            return
        url = self.url_entry.get().strip()
        if not url:
            self.log("Please enter a valid URL first.")
            return

        self.is_downloading = True
        self.dl_btn.configure(state="disabled", text="Downloading...")
        self.progress.set(0.1)

        mode = self.mode_menu.get()
        fmt = self.format_menu.get()
        quality = self.quality_menu.get()
        bitrate = self.bitrate_menu.get().replace("kbps", "")

        threading.Thread(
            target=self._run_download_worker,
            args=(url, mode, fmt, quality, bitrate),
            daemon=True,
        ).start()

    def _run_download_worker(self, url: str, mode: str, fmt: str, quality: str, bitrate: str) -> None:
        try:
            if is_spotify_url(url):
                self._download_spotify(url, fmt, bitrate)
            else:
                self._download_ytdlp(url, mode, fmt, quality, bitrate)
            self.after(0, lambda: self.progress.set(1.0))
            self.log("Download completed.")
        except Exception as exc:
            self.log(f"[ERROR] {exc}")
            self.log(traceback.format_exc())
            self.after(0, lambda: self.progress.set(0.0))
        finally:
            self.is_downloading = False
            self.after(0, lambda: self.dl_btn.configure(state="normal", text="Download"))

    def _download_spotify(self, url: str, fmt: str, bitrate: str) -> None:
        standalone_dir = self.downloads_dir / "Standalone Downloads"
        standalone_dir.mkdir(parents=True, exist_ok=True)
        out_template = str(
            self.downloads_dir / "{list-name}/{track-number:02d} - {artists} - {title}.{output-ext}"
        )
        spotdl_fmt = (
            fmt.lower() if fmt.lower() in {"mp3", "flac", "ogg", "opus", "m4a", "wav"} else "mp3"
        )

        args = [
            "download",
            url,
            "--format",
            spotdl_fmt,
            "--bitrate",
            f"{bitrate}k",
            "--output",
            out_template,
        ]
        if self.ffmpeg_path:
            args.extend(["--ffmpeg", str(self.ffmpeg_path)])

        self.log(f"Running spotdl for: {url}")

        # Never run `sys.executable -m spotdl` when frozen, because sys.executable is this app.
        spotdl_bin = shutil.which("spotdl")
        if not spotdl_bin and not getattr(sys, "frozen", False):
            candidate_bin = Path(sys.executable).resolve().parent / (
                "spotdl.exe" if os.name == "nt" else "spotdl"
            )
            if candidate_bin.exists():
                spotdl_bin = str(candidate_bin)

        if spotdl_bin:
            cmd = [spotdl_bin, *args]
            self.log(f"[CMD] {' '.join(cmd)}")
            proc = subprocess.Popen(
                cmd,
                cwd=str(standalone_dir),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            assert proc.stdout is not None
            for line in proc.stdout:
                self.log(line)
            rc = proc.wait()
            if rc != 0:
                self.log(
                    f"[WARN] spotdl exited with status {rc}; some tracks may have been skipped or failed."
                )
            return

        if getattr(sys, "frozen", False):
            raise RuntimeError(
                "spotdl executable was not found in PATH for this frozen build."
            )

        python_bin = shutil.which("python3") or shutil.which("python")
        if python_bin and Path(python_bin).resolve() != Path(sys.executable).resolve():
            cmd = [python_bin, "-m", "spotdl", *args]
            self.log(f"[CMD] {' '.join(cmd)}")
            proc = subprocess.Popen(
                cmd,
                cwd=str(standalone_dir),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            assert proc.stdout is not None
            for line in proc.stdout:
                self.log(line)
            rc = proc.wait()
            if rc != 0:
                self.log(
                    f"[WARN] spotdl exited with status {rc}; some tracks may have been skipped or failed."
                )
            return

        raise RuntimeError(
            "Could not locate a standalone spotdl command or external Python interpreter."
        )

    def _download_ytdlp(self, url: str, mode: str, fmt: str, quality: str, bitrate: str) -> None:
        standalone_dir = self.downloads_dir / "Standalone Downloads"
        standalone_dir.mkdir(parents=True, exist_ok=True)

        cookie_file = self.portable_root / "cookies.txt"
        use_cookies = cookie_file.exists() and cookie_file.is_file()

        probe_opts: dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "extract_flat": "in_playlist",
            "ignoreerrors": True,
            "nocolor": True,
        }
        if use_cookies:
            probe_opts["cookiefile"] = str(cookie_file)

        with yt_dlp.YoutubeDL(probe_opts) as ydl:
            info = ydl.extract_info(url, download=False)

        is_playlist = bool(info and info.get("_type") == "playlist")
        if is_playlist:
            playlist_title = info.get("title") or "Playlist"
            out_tmpl = str(
                self.downloads_dir / "%(playlist_title)s/%(playlist_index)02d - %(title)s.%(ext)s"
            )
            self.log(f"Playlist detected: {playlist_title}")
        else:
            out_tmpl = str(standalone_dir / "%(title)s.%(ext)s")
            self.log("Single media item detected -> Standalone Downloads")

        def _progress_hook(d: dict[str, Any]) -> None:
            if d.get("status") == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                downloaded = d.get("downloaded_bytes") or 0
                if total > 0:
                    pct = min(0.95, downloaded / total)
                    self.after(0, lambda p=pct: self.progress.set(p))

        ydl_opts: dict[str, Any] = {
            "outtmpl": out_tmpl,
            "format": build_ytdlp_format_string(mode, quality),
            "noplaylist": not is_playlist,
            "ignoreerrors": True,
            "nocolor": True,
            "retries": 3,
            "fragment_retries": 3,
            "sleep_requests": 1,
            "sleep_interval": 3,
            "max_sleep_interval": 8,
            "progress_hooks": [_progress_hook],
            "quiet": True,
            "no_warnings": True,
        }
        if use_cookies:
            ydl_opts["cookiefile"] = str(cookie_file)

        if self.ffmpeg_path:
            ydl_opts["ffmpeg_location"] = str(self.ffmpeg_path.parent)

        if mode == "Audio Only":
            ydl_opts["postprocessors"] = [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": fmt.lower(),
                    "preferredquality": bitrate,
                }
            ]
        else:
            ydl_opts["merge_output_format"] = fmt.lower()

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])


if __name__ == "__main__":
    app = UniversalDownloaderApp()
    app.mainloop()