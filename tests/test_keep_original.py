"""Exercise vuconvert on temporary videos using ffmpeg and ffprobe on PATH."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


def make_clip(path, codec="mpeg4"):
    subprocess.run([
        "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=size=64x64:rate=5",
        "-t", "1", "-c:v", codec, str(path),
    ], check=True)


def convert(folder, *options):
    source = Path(__file__).resolve().parents[1] / "src"
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join([str(source), env.get("PYTHONPATH", "")])
    subprocess.run([
        sys.executable, "-m", "video_processing_utils.convert_video",
        "--path", str(folder), "--video", "h264", *options,
    ], env=env, check=True)


def codec(path):
    return subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=codec_name", "-of", "csv=p=0", str(path),
    ], text=True).strip()


def snapshot(root):
    return {path: (hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns)
            for path in root.rglob("*") if path.is_file()}


class KeepOriginalTest(unittest.TestCase):
    def test_local_ffmpeg_without_path(self):
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg or not shutil.which("ffprobe", path=os.path.dirname(ffmpeg)):
            self.skipTest("This test needs ffmpeg and ffprobe in the same directory")
        bin_dir = Path(ffmpeg).absolute().parent

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            nested = root / "subdir"
            nested.mkdir()
            make_clip(nested / "clip.avi")

            with patch.dict(os.environ, {"VU_FFMPEG_DIR": str(bin_dir), "PATH": ""}):
                convert(root, "--recursive", "--keep-original")

            self.assertEqual(codec(nested / "clip.mp4"), "h264")
            self.assertEqual(codec(nested / "clip.avi"), "mpeg4")

    def test_keep_original_recursively(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            nested = root / "subdir"
            nested.mkdir()
            make_clip(root / "clip.mp4")
            make_clip(root / "clip-1.mp4", "libx264")
            make_clip(nested / "movie.mkv")
            make_clip(nested / "other.avi")
            originals = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}

            convert(root, "--recursive", "--keep-original")

            for path, data in originals.items():
                self.assertEqual(path.read_bytes(), data, path)
            for path in (root / "clip-2.mp4", nested / "movie-1.mkv", nested / "other.mp4"):
                self.assertEqual(codec(path), "h264", path)

            first_run = snapshot(root)
            convert(root, "--recursive", "--keep-original")
            self.assertEqual(snapshot(root), first_run)

    def test_keep_original_checks_past_gaps_and_incomplete_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "take [2].avi"
            output = root / "take [2].mp4"
            make_clip(source)
            convert(root, "--keep-original")
            output.rename(root / "take [2]-3.mp4")
            output.write_bytes(b"incomplete")

            first_run = snapshot(root)
            convert(root, "--keep-original")
            self.assertEqual(snapshot(root), first_run)

            # Replacing the source invalidates the previous conversion.
            source.unlink()
            make_clip(source, "mjpeg")
            convert(root, "--keep-original")
            self.assertEqual(codec(root / "take [2]-1.mp4"), "h264")
            self.assertEqual(output.read_bytes(), b"incomplete")

    def test_replace_by_default(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "clip.mp4"
            make_clip(path)
            convert(path.parent)
            self.assertEqual(codec(path), "h264")
            self.assertEqual(list(path.parent.iterdir()), [path])
