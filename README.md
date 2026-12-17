# Internet Downloader

A small Windows desktop app for queuing YouTube and other yt-dlp-supported video/audio links. It uses the best format available by default and lets each queued link choose its own media type and quality.

## Requirements

- Python 3.10 or newer
- FFmpeg on `PATH` for video merging and MP3 conversion. Install FFmpeg separately and confirm `ffmpeg -version` works in a new terminal.
## Run on Windows

The easiest option is to double-click `run_downloader.bat` in this folder. It automatically switches to the project folder, creates a local Python environment, installs the dependency, and starts the app. The first launch requires internet access for the package install.

If using PowerShell, first switch to the folder containing `app.py` and `requirements.txt`; do not run these commands from `C:\Windows\System32`:

```powershell
cd "C:\path\to\Downloader"
python -m pip install -r .\requirements.txt
python .\app.py
```

If the folder is somewhere else, replace the path with the actual folder containing the files.


The app remembers the selected video and audio folders in the current user's application data. The folders are created automatically when the first matching download starts.

## Use

1. Pick the video and audio destination folders once with **Browse…**.
2. Paste one or more links, one per line.
3. Choose **Video** or **Audio**, then choose the quality for those links.
4. Click **Add to queue**. Repeat with different settings for other links.
5. Click **Start queue**.

Video quality chooses the best stream at or below the selected maximum height. **Highest available** does not impose a height limit. Audio **Highest available** keeps the best source audio; MP3 options convert it to the selected bitrate and require FFmpeg.

A failed item does not stop the rest of the queue. **Cancel current** cancels the active item and continues with the next queued item. **Clear finished** removes completed and cancelled rows from the view.
