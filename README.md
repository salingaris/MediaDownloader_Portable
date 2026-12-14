# Universal Media Downloader (Portable USB)

Self-contained portable media downloader for Windows and Linux powered by `yt-dlp`, `spotdl`, `FFmpeg`, and `CustomTkinter`.

## Structure
- `Start_Universal.bat` / `Start_Universal.sh` — Entry points (`Start_Universal.sh` handles `noexec` USB mounts automatically).
- `Source/Universal_Manager.py` — OS detection, build health check, auto-rebuild, and launcher entry.
- `Source/launcher.py` — Build status and portable executable launcher.
- `Source/setup_app.py` — Dependency installer, FFmpeg bundler, and PyInstaller builder.
- `Source/downloader.py` — Dark-mode CustomTkinter media downloader GUI.
- `Source/requirements.txt` — Python dependencies.