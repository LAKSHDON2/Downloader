"""Small desktop video/audio downloader built on yt-dlp.

Run with: python app.py
"""

from __future__ import annotations

import json
import os
import shutil
import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from tkinter import BOTH, END, LEFT, RIGHT, X, StringVar, Tk, filedialog, messagebox
from tkinter import ttk
from typing import Any

try:
    import yt_dlp
    from yt_dlp.utils import DownloadCancelled
except ImportError:  # Keep the app importable so the UI can show a useful setup error.
    yt_dlp = None

    class DownloadCancelled(Exception):
        """Fallback used when yt-dlp is not installed."""


VIDEO_QUALITIES = (
    "Highest available",
    "2160p (4K)",
    "1440p",
    "1080p",
    "720p",
    "480p",
    "360p",
)
AUDIO_QUALITIES = (
    "Highest available",
    "MP3 320 kbps",
    "MP3 256 kbps",
    "MP3 192 kbps",
    "MP3 128 kbps",
)
VIDEO_HEIGHTS = {
    "2160p (4K)": 2160,
    "1440p": 1440,
    "1080p": 1080,
    "720p": 720,
    "480p": 480,
    "360p": 360,
}
AUDIO_BITRATES = {
    "MP3 320 kbps": "320",
    "MP3 256 kbps": "256",
    "MP3 192 kbps": "192",
    "MP3 128 kbps": "128",
}


@dataclass
class DownloadItem:
    url: str
    media_type: str
    quality: str
    item_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    status: str = "Queued"
    progress: str = ""
    error: str = ""


class SettingsStore:
    """Persists the two destination folders in the normal per-user app-data folder."""

    def __init__(self) -> None:
        app_data = os.environ.get("APPDATA")
        base = Path(app_data) if app_data else Path.home() / ".config"
        self.path = base / "InternetDownloader" / "settings.json"
        self.defaults = {
            "video_folder": str(Path.home() / "Downloads" / "Videos"),
            "audio_folder": str(Path.home() / "Downloads" / "Audio"),
        }

    def load(self) -> dict[str, str]:
        try:
            values = json.loads(self.path.read_text(encoding="utf-8"))
            return {**self.defaults, **{k: str(v) for k, v in values.items() if k in self.defaults}}
        except (OSError, ValueError, TypeError):
            return self.defaults.copy()

    def save(self, values: dict[str, str]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(values, indent=2), encoding="utf-8")


class DownloaderApp:
    def __init__(self, root: Tk) -> None:
        self.root = root
        self.root.title("Internet Downloader")
        self.root.geometry("980x640")
        self.root.minsize(760, 500)

        self.settings_store = SettingsStore()
        settings = self.settings_store.load()
        self.video_folder = StringVar(value=settings["video_folder"])
        self.audio_folder = StringVar(value=settings["audio_folder"])
        self.media_type = StringVar(value="Video")
        self.quality = StringVar(value=VIDEO_QUALITIES[0])
        self.status_text = StringVar(value="Ready")

        self.items: list[DownloadItem] = []
        self.items_lock = threading.Lock()
        self.worker: threading.Thread | None = None
        self.cancel_event = threading.Event()

        self._build_ui()
        self._update_quality_values()
        self.root.protocol("WM_DELETE_WINDOW", self._close)

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=12)
        outer.pack(fill=BOTH, expand=True)

        settings_frame = ttk.LabelFrame(outer, text="Download folders", padding=8)
        settings_frame.pack(fill=X, pady=(0, 10))
        self._folder_row(settings_frame, "Video folder", self.video_folder, 0)
        self._folder_row(settings_frame, "Audio folder", self.audio_folder, 1)

        add_frame = ttk.LabelFrame(outer, text="Add links", padding=8)
        add_frame.pack(fill=X, pady=(0, 10))
        ttk.Label(add_frame, text="One URL per line").grid(row=0, column=0, sticky="nw")
        self.url_text = ttk.Entry(add_frame)
        self.url_text.grid(row=0, column=1, rowspan=2, sticky="ew", padx=8)
        self.url_text.bind("<Return>", lambda _event: self.add_links())
        ttk.Label(add_frame, text="Type").grid(row=0, column=2, sticky="w")
        self.type_combo = ttk.Combobox(
            add_frame,
            textvariable=self.media_type,
            values=("Video", "Audio"),
            state="readonly",
            width=14,
        )
        self.type_combo.grid(row=0, column=3, sticky="ew", padx=(6, 0))
        self.type_combo.bind("<<ComboboxSelected>>", lambda _event: self._update_quality_values())
        ttk.Label(add_frame, text="Quality").grid(row=1, column=2, sticky="w")
        self.quality_combo = ttk.Combobox(add_frame, textvariable=self.quality, state="readonly", width=18)
        self.quality_combo.grid(row=1, column=3, sticky="ew", padx=(6, 0))
        ttk.Button(add_frame, text="Add to queue", command=self.add_links).grid(
            row=0, column=4, rowspan=2, padx=(10, 0), sticky="ns"
        )
        add_frame.columnconfigure(1, weight=1)

        queue_frame = ttk.LabelFrame(outer, text="Queue", padding=8)
        queue_frame.pack(fill=BOTH, expand=True)
        columns = ("number", "type", "quality", "url", "status")
        self.queue_view = ttk.Treeview(queue_frame, columns=columns, show="headings", selectmode="browse")
        headings = {
            "number": ("#", 45),
            "type": ("Type", 75),
            "quality": ("Quality", 140),
            "url": ("URL", 420),
            "status": ("Status", 180),
        }
        for column, (heading, width) in headings.items():
            self.queue_view.heading(column, text=heading)
            self.queue_view.column(column, width=width, anchor="w")
        scroll = ttk.Scrollbar(queue_frame, orient="vertical", command=self.queue_view.yview)
        self.queue_view.configure(yscrollcommand=scroll.set)
        self.queue_view.pack(side=LEFT, fill=BOTH, expand=True)
        scroll.pack(side=RIGHT, fill="y")

        controls = ttk.Frame(outer)
        controls.pack(fill=X, pady=(10, 0))
        ttk.Button(controls, text="Start queue", command=self.start_queue).pack(side=LEFT)
        ttk.Button(controls, text="Cancel current", command=self.cancel_current).pack(side=LEFT, padx=6)
        ttk.Button(controls, text="Clear finished", command=self.clear_finished).pack(side=LEFT)
        ttk.Label(controls, textvariable=self.status_text).pack(side=RIGHT)

        if yt_dlp is None:
            self.status_text.set("yt-dlp is not installed — install requirements first")

    def _folder_row(self, parent: ttk.LabelFrame, label: str, variable: StringVar, row: int) -> None:
        ttk.Label(parent, text=label, width=14).grid(row=row, column=0, sticky="w", pady=3)
        entry = ttk.Entry(parent, textvariable=variable)
        entry.grid(row=row, column=1, sticky="ew", padx=8, pady=3)
        ttk.Button(parent, text="Browse…", command=lambda: self.choose_folder(variable)).grid(
            row=row, column=2, pady=3
        )
        parent.columnconfigure(1, weight=1)

    def choose_folder(self, variable: StringVar) -> None:
        selected = filedialog.askdirectory(initialdir=variable.get() or str(Path.home()))
        if selected:
            variable.set(selected)
            self._save_settings()

    def _save_settings(self) -> None:
        try:
            self.settings_store.save({"video_folder": self.video_folder.get(), "audio_folder": self.audio_folder.get()})
        except OSError as exc:
            messagebox.showerror("Settings error", f"Could not save download folders:\n{exc}")

    def _update_quality_values(self) -> None:
        values = VIDEO_QUALITIES if self.media_type.get() == "Video" else AUDIO_QUALITIES
        self.quality_combo["values"] = values
        if self.quality.get() not in values:
            self.quality.set(values[0])

    def add_links(self) -> None:
        raw = self.url_text.get().strip()
        urls = [line.strip() for line in raw.splitlines() if line.strip()]
        if not urls:
            messagebox.showinfo("Add links", "Paste at least one URL first.")
            return
        for url in urls:
            if not (url.startswith("http://") or url.startswith("https://")):
                messagebox.showwarning("Invalid URL", f"Skipped URL without http:// or https://:\n{url}")
                continue
            self.items.append(DownloadItem(url, self.media_type.get(), self.quality.get()))
        self.url_text.delete(0, END)
        self._refresh_queue()
        self.status_text.set(f"{len(self.items)} link(s) in queue")

    def _refresh_queue(self) -> None:
        for child in self.queue_view.get_children():
            self.queue_view.delete(child)
        with self.items_lock:
            items = list(self.items)
        for number, item in enumerate(items, 1):
            self.queue_view.insert(
                "",
                END,
                iid=item.item_id,
                values=(number, item.media_type, item.quality, item.url, self._display_status(item)),
            )

    @staticmethod
    def _display_status(item: DownloadItem) -> str:
        if item.status == "Downloading" and item.progress:
            return f"Downloading — {item.progress}"
        if item.status == "Failed" and item.error:
            return f"Failed — {item.error[:80]}"
        return item.status

    def start_queue(self) -> None:
        if yt_dlp is None:
            messagebox.showerror("Missing dependency", "Install dependencies with:\n\npython -m pip install -r requirements.txt")
            return
        self._save_settings()
        with self.items_lock:
            has_work = any(item.status == "Queued" for item in self.items)
        if not has_work:
            self.status_text.set("No queued links")
            return
        if self.worker and self.worker.is_alive():
            self.status_text.set("Queue is already running")
            return
        self.cancel_event.clear()
        self.worker = threading.Thread(target=self._run_queue, name="download-queue", daemon=True)
        self.worker.start()
        self.status_text.set("Queue started")

    def cancel_current(self) -> None:
        if self.worker and self.worker.is_alive():
            self.cancel_event.set()
            self.status_text.set("Cancelling current download…")
        else:
            self.status_text.set("Queue is not running")

    def clear_finished(self) -> None:
        with self.items_lock:
            self.items = [item for item in self.items if item.status not in {"Completed", "Cancelled"}]
        self._refresh_queue()

    def _run_queue(self) -> None:
        while True:
            with self.items_lock:
                item = next((entry for entry in self.items if entry.status == "Queued"), None)
                if item:
                    item.status = "Downloading"
                    item.progress = "starting"
            if item is None:
                self.root.after(0, lambda: self.status_text.set("Queue complete"))
                self.root.after(0, self._refresh_queue)
                return

            self.root.after(0, self._refresh_queue)
            self.cancel_event.clear()
            try:
                self._download(item)
            except DownloadCancelled:
                with self.items_lock:
                    item.status = "Cancelled"
                    item.progress = ""
                self.root.after(0, lambda: self.status_text.set("Download cancelled; continuing queue"))
            except Exception as exc:  # yt-dlp exposes several backend-specific exception types.
                with self.items_lock:
                    item.status = "Failed"
                    item.error = str(exc).splitlines()[0] if str(exc) else "Unknown error"
                self.root.after(0, lambda: self.status_text.set(f"Failed: {item.error[:100]}"))
            else:
                with self.items_lock:
                    item.status = "Completed"
                    item.progress = ""
                self.root.after(0, lambda: self.status_text.set("Download complete"))
            self.root.after(0, self._refresh_queue)

    def _download(self, item: DownloadItem) -> None:
        folder = Path(self.video_folder.get() if item.media_type == "Video" else self.audio_folder.get()).expanduser()
        folder.mkdir(parents=True, exist_ok=True)
        options: dict[str, Any] = {
            "outtmpl": str(folder / "%(title)s.%(ext)s"),
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "progress_hooks": [lambda data: self._progress_hook(item, data)],
        }
        if item.media_type == "Video":
            height = VIDEO_HEIGHTS.get(item.quality)
            options.update(
                {
                    "format": (
                        f"bestvideo[height<={height}]+bestaudio/best[height<={height}]"
                        if height
                        else "bestvideo+bestaudio/best"
                    ),
                    "merge_output_format": "mp4",
                }
            )
        else:
            options["format"] = "bestaudio/best"
            bitrate = AUDIO_BITRATES.get(item.quality)
            if bitrate:
                options["postprocessors"] = [
                    {
                        "key": "FFmpegExtractAudio",
                        "preferredcodec": "mp3",
                        "preferredquality": bitrate,
                    }
                ]
        with yt_dlp.YoutubeDL(options) as downloader:
            downloader.download([item.url])

    def _progress_hook(self, item: DownloadItem, data: dict[str, Any]) -> None:
        if self.cancel_event.is_set():
            raise DownloadCancelled()
        status = data.get("status")
        if status == "downloading":
            percent = data.get("_percent_str", "").strip()
            speed = data.get("_speed_str", "").strip()
            eta = data.get("_eta")
            progress = f"{percent}"
            if speed:
                progress += f" at {speed}"
            if eta is not None:
                progress += f", ETA {eta}s"
            with self.items_lock:
                item.progress = progress
            self.root.after(0, self._refresh_queue)
        elif status == "finished":
            with self.items_lock:
                item.progress = "processing"
            self.root.after(0, self._refresh_queue)

    def _close(self) -> None:
        if self.worker and self.worker.is_alive():
            if not messagebox.askyesno("Exit", "A download is running. Exit anyway?"):
                return
            self.cancel_event.set()
        self._save_settings()
        self.root.destroy()


def main() -> None:
    root = Tk()
    DownloaderApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
