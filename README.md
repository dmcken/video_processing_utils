# Video Processing utils
General video processing utilities (mostly using ffmpeg).

## Install:

### Prerequisites
* Install `ffmpeg` and `ffprobe` on your `PATH`, or use a local build as described below.
* `vuembedsub` additionally requires `mkvmerge` (from [mkvtoolnix](https://mkvtoolnix.download/)) on the path.

### Using a local FFmpeg build

To use a separate static build without changing the system installation,
set `VU_FFMPEG_DIR` to the absolute directory containing both executables:

```bash
VU_FFMPEG_DIR=/opt/ffmpeg/bin vucheck '*.mp4'
```

In PowerShell, set `$env:VU_FFMPEG_DIR = 'C:\Tools\ffmpeg\bin'` before running
a command. A missing executable in that directory is an error. Unset the
variable to use `PATH` again. This setting does not affect `mkvmerge`.

### Prerequisites (win 11)

```
winget install Git.Git
winget install ffmpeg
```

### Installation via PIP

Depending on your environment a venv may be required, see [venv](https://docs.python.org/3/library/venv.html) for an directions on how to setup and activate a venv.

```bash
pip install -U git+https://github.com/dmcken/video_processing_utils.git
or
python3 -m pip install -U git+https://github.com/dmcken/video_processing_utils.git
```

### Installation via uv

uv can manage the environments for you, install directions available [here](https://docs.astral.sh/uv/getting-started/installation/).

```bash
uv tool install git+https://github.com/dmcken/video_processing_utils.git
```

Output:

```bash
Installed 6 executables: vucheck, vuconcat, vucontainer, vuconvert, vudupcheck, vuembedsub
```

To upgrade later, run `uv tool upgrade video_processing_utils`.

## Commands Exposed

Most commands are prefixed with vu (video utilities) and their role.

| command | description |
| --------| ----------- |
| vucheck | Check media files for decode errors by fully decoding them via ffmpeg; reports which files have problems. |
| vuconcat | Concatenate multiple video files of the same format together, creating chapter markers at concatenation points. |
| vucontainer | Convert video files between containers (e.g. .mkv/.m2ts to .mp4/.mkv) without re-encoding. |
| vuconvert | Bulk conversion of video files in a folder, output codec can be specified. |
| vudupcheck | Scan a media library and report likely-duplicate videos (different resolution/bitrate/codec, or the same content with an intro/outro added) for manual review. Never deletes anything. |
| vuembedsub | Embed external subtitle files (e.g. .srt) into a .mkv as new subtitle tracks, without re-encoding and without touching any subtitles already in the file. |

### Keeping originals with vuconvert

```bash
vuconvert --path ./videos --recursive --keep-original
```

By default, a successful conversion replaces the original. With
`--keep-original`, the converted file is saved alongside the source.
If the output name is taken, `vuconvert` uses the next available suffix.
For example, converting `clip.mp4` writes `clip-1.mp4`, or `clip-2.mp4`
if the first copy already exists.

On re-runs, `--keep-original` skips a source when the plain or a numbered
output has the requested video codec, a matching source tag and the expected
duration. The tag identifies the original by name, size and modification time.
Older, untagged files are left alone and may cause one extra conversion.
In this mode, `Dir difference` and `Total difference` count bytes added.

### vuembedsub usage

```bash
vuembedsub --video "Movie.mkv" --sub "Movie[ENG].srt" --title English
```

- Only works on `.mkv` files - it shells out to `mkvmerge` rather than ffmpeg, specifically because ffmpeg's own SRT reader silently drops any subtitle-styling syntax it doesn't recognise (e.g. positioned/faded title cards some subtitle files use), while `mkvmerge` preserves the subtitle file's content exactly as authored.
- Repeat `--sub` to embed multiple subtitle files in one pass; `--lang`/`--title` are matched to the `--sub` at the same position.
- If `--lang` is omitted for a given subtitle, a `[XXX]`-style tag in that file's own name is used automatically (e.g. `Movie[ENG].srt` -> language `eng`).
- The video is rewritten via a temporary file and only replaced once mkvmerge finishes successfully; the subtitle file(s) are never modified or deleted.

## Functions:

TODO: move to some auotmatic doc generator from docstrings.
