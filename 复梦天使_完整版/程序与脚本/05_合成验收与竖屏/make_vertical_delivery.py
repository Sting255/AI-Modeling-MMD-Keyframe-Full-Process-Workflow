from pathlib import Path
import csv
import subprocess


ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "服务器渲染" / "angel_vertical_final1217"
RENDER = FOLDER / "渲染"
PARTS = sorted(RENDER.glob("part_*.mp4"),
               key=lambda path: int(path.stem.split("_")[1]))
SOURCE = ROOT / "制作" / "动作" / "第十版" / "复梦天使_中文版.wav"


def run(*args):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *map(str, args)],
                   check=True)


def main():
    expected = 8073
    total_frames = 0
    for path in PARTS:
        start, end = map(int, path.stem.split("_")[1:])
        if start != expected:
            raise ValueError(f"帧段不连续 {path}")
        with path.with_suffix(".csv").open(encoding="utf-8-sig") as stream:
            rows = list(csv.DictReader(stream))
        frames = end - start + 1
        if len(rows) != frames * 3:
            raise ValueError(f"网格记录不完整 {path}")
        expected = end + 1
        total_frames += frames
    if expected != 11116:
        raise ValueError(f"竖屏帧段结尾为 {expected - 1}")

    playlist = FOLDER / "segments.txt"
    playlist.write_text("".join(
        f"file '{path.resolve().as_posix()}'\n" for path in PARTS), encoding="utf-8")
    video = FOLDER / "video_only.mp4"
    audio = FOLDER / "副歌音频.m4a"
    output = FOLDER / "复梦天使_竖屏短视频.mp4"
    run("-f", "concat", "-safe", "0", "-i", playlist, "-c", "copy",
        "-movflags", "+faststart", video)
    offset = (8073 - 1) / 60
    duration = total_frames / 60
    run("-ss", f"{offset:.9f}", "-t", f"{duration:.9f}", "-i", SOURCE,
        "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "320k", audio)
    run("-i", video, "-i", audio, "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy", "-c:a", "copy", "-movflags", "+faststart",
        "-metadata", "title=复梦天使 竖屏短视频",
        "-metadata", "comment=第三轮物理增强版", output)
    video.unlink()
    audio.unlink()
    print(output, output.stat().st_size)


if __name__ == "__main__":
    main()
