"""CPU-only comparison and flash checks for the native 60 fps render."""

import argparse
from fractions import Fraction
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "制作" / "原生60帧"
MASTER = ROOT / "制作" / "动作" / "第十版" / "复梦天使_中文版.wav"
FFMPEG = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-filter_threads", "2",
          "-filter_complex_threads", "2"]
SEGMENTS = [(0, 5), (32, 37), (87, 90), (115, 118), (124, 131)]


def read_video(path, *args):
    return subprocess.check_output([*FFMPEG, "-threads", "2", "-i", path, *args, "-"])


def check_timing(path, count, fps, size=None):
    rows = read_video(path, "-map", "0:v:0", "-c", "copy", "-f", "framecrc").decode().splitlines()
    base = Fraction(next(row.split()[-1] for row in rows if row.startswith("#tb")))
    dimensions = next(row.split()[-1] for row in rows if row.startswith("#dimensions"))
    stamps = sorted(int(row.split(",")[2]) for row in rows if row.startswith("0,"))
    if (count is not None and len(stamps) != count) or (size and dimensions != size):
        raise ValueError(f"{path} 实际 {dimensions} / {len(stamps)} 帧，预期 {size or '任意尺寸'} / {count} 帧")
    for index, stamp in enumerate(stamps):
        if abs(stamp * base - Fraction(index, fps)) > Fraction(1, 2000):
            raise ValueError(f"{path} 第 {index} 帧时间戳异常，预期 {fps} fps")
    return len(stamps)


def timecode(frame):
    seconds, sub = divmod(int(frame), 60)
    return f"{seconds // 60:02}:{seconds % 60:02}:{sub:02}"


def inspect_video(path, boundaries):
    data = read_video(path, "-map", "0:v:0", "-vf", "scale=64:36:flags=area,format=rgb24",
                      "-fps_mode", "passthrough", "-f", "rawvideo")
    frames = np.frombuffer(data, np.uint8).reshape(-1, 36, 64, 3)
    if len(frames) != boundaries[-1]:
        raise ValueError(f"{path} 实际解码 {len(frames)} 帧，预期 {boundaries[-1]}")
    print(f"{path.name} 共 {len(frames)} 帧，帧号从 0 开始，时间码为 分:秒:帧")
    suspects = []
    previous = None
    for start, end in zip(boundaries, boundaries[1:]):
        clip = frames[start:end].astype(np.int16)
        means = clip.mean(axis=(1, 2, 3))
        delta = np.abs(np.diff(clip, axis=0)).mean(axis=(1, 2, 3))
        seam = "" if previous is None else f"，跨段平均绝对差 {np.abs(clip[0] - previous).mean():.2f}"
        print(f"[{start}, {end}) 首三帧 RGB 均值 {means[:3].round(1)}，"
              f"首尾帧与相邻帧差 {delta[0]:.2f} / {delta[-1]:.2f}{seam}")
        previous = clip[-1]
        flags = set(np.flatnonzero((means < 3) | (means > 252)))
        if delta[0] > max(12, 3 * np.median(delta[1:10])):
            flags.add(0)
        if delta[-1] > max(12, 3 * np.median(delta[-10:-1])):
            flags.add(len(clip) - 1)
        for width in (1, 2, 3):
            jump = np.minimum(delta[:-width], delta[width:])
            for before in np.flatnonzero(jump > 10):
                after = before + width + 1
                if np.abs(clip[before] - clip[after]).mean() < jump[before] * .55:
                    flags.update(range(before + 1, after))
        suspects.extend(start + int(index) for index in sorted(flags))
    print(f"疑似闪屏或黑白帧 {len(suspects)} 帧", " ".join(
        f"{index}({timecode(index)})" for index in suspects[:80]))
    return suspects


def headers(frames, boundaries):
    font = ImageFont.truetype("msyh.ttc", 24)
    for segment, (start, end) in enumerate(zip(boundaries, boundaries[1:]), 1):
        bar = Image.new("RGB", (1920, 56), "#101822")
        draw = ImageDraw.Draw(bar)
        for offset, title, color in [(0, "原片", "#70dfd1"), (960, "三渲二", "#ffbc76")]:
            draw.rectangle((offset + 20, 16, offset + 24, 40), color)
            draw.text((offset + 38, 28), title, fill=color, font=font, anchor="lm")
        draw.text((1390, 28), f"第 {segment} 段     原片时间码（分:秒:帧）",
                  fill="#bacada", font=font, anchor="lm")
        for frame in frames[start:end]:
            draw.rectangle((1760, 0, 1919, 55), "#101822")
            draw.text((1898, 28), timecode(frame), fill="white", font=font, anchor="rm")
            yield bar.tobytes()


def compose(source, render, frames, boundaries, normal, slow):
    spans = [(int(frames[start]), int(frames[end - 1]) + 1)
             for start, end in zip(boundaries, boundaries[1:])]
    select = "+".join(f"between(n,{start},{end - 1})" for start, end in spans)
    filters = [
        f"[0:v]trim=end_frame={spans[-1][1]},select='{select}',scale=960:540:flags=lanczos,"
        "setsar=1,format=yuv420p,settb=1/60,setpts=N[left]",
        "[1:v]setsar=1,format=yuv420p,settb=1/60,setpts=N[right]",
        "[left][right]hstack=shortest=1[pair]",
        "[3:v]format=yuv420p[pairtitle]",
        "[pairtitle][pair]vstack=shortest=1,split[video][copy]",
        "[copy]settb=1/30,setpts=N[slow]",
        f"[2:a]aresample=48000,asplit={len(spans)}" + "".join(f"[s{idx}]" for idx in range(len(spans))),
    ]
    for idx, (start, end) in enumerate(spans):
        filters.append(f"[s{idx}]atrim=start_sample={start * 800}:end_sample={end * 800},"
                       f"asetpts=PTS-STARTPTS,afade=t=in:ss=0:ns=480,"
                       f"afade=t=out:ss={(end - start) * 800 - 480}:ns=480[a{idx}]")
    filters.append("".join(f"[a{idx}]" for idx in range(len(spans))) +
                   f"concat=n={len(spans)}:v=0:a=1[audio]")
    encode = ["-c:v", "libx264", "-threads", "3", "-preset", "veryfast", "-crf", "16",
              "-fps_mode", "cfr", "-movflags", "+faststart"]
    command = [*FFMPEG, "-threads", "3", "-i", source, "-threads", "2", "-i", render,
               "-i", MASTER, "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", "1920x56",
               "-framerate", "60", "-i", "pipe:0", "-filter_complex", ";".join(filters),
               "-map", "[video]", "-map", "[audio]", *encode, "-r", "60", "-c:a", "aac",
               "-b:a", "320k", normal, "-map", "[slow]", "-an", *encode, "-r", "30", slow]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as process:
        with process.stdin:
            for header in headers(frames, boundaries):
                process.stdin.write(header)
        if process.wait():
            raise subprocess.CalledProcessError(process.returncode, command)


def review(folder, render):
    source = next((ROOT / "动作参考").glob("*35683241822.mp4"))
    with np.load(folder / "motion.npz") as motion:
        frames = motion["frame"]
    expected = np.concatenate([np.arange(start * 60, end * 60) for start, end in SEGMENTS])
    if not np.array_equal(frames, expected):
        raise ValueError("motion.npz 的 frame 应为五段原片的 1380 个连续段内帧号，从 0 开始")
    boundaries = [0, *(np.flatnonzero(np.diff(frames) != 1) + 1).tolist(), len(frames)]
    check_timing(render, len(frames), 60, "960x540")
    inspect_video(render, boundaries)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        work = Path(temp)
        normal = work / "原速对照.mp4"
        slow = work / "半速对照.mp4"
        if render.resolve() in {(folder / path.name).resolve() for path in (normal, slow)}:
            raise ValueError("输入不能与输出同名")
        compose(source, render, frames, boundaries, normal, slow)
        check_timing(normal, len(frames), 60, "1920x596")
        audio = read_video(normal, "-map", "0:a:0", "-ac", "1", "-ar", "48000", "-f", "s16le")
        if abs(len(audio) // 2 - len(frames) * 800) > 1024:
            raise ValueError("中文母带长度异常")
        check_timing(slow, len(frames), 30, "1920x596")
        indices = [index for start, end in zip(boundaries, boundaries[1:])
                   for index in (start, (start + end) // 2, end - 1)]
        select = "+".join(f"eq(n,{index})" for index in indices)
        subprocess.run([*FFMPEG, "-threads", "2", "-i", normal, "-vf", f"select='{select}'",
                        "-fps_mode", "passthrough", "-threads", "2", work / "%02d.png"], check=True)
        for number, index in enumerate(indices, 1):
            (work / f"{number:02}.png").replace(folder / f"同帧对照_{index:04}_原片{int(frames[index]):05}.png")
        for video in (normal, slow):
            video.replace(folder / video.name)
        print(f"已输出原速、半速和 {len(indices)} 张同帧对照图至 {folder}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--full", action="store_true", help="只检查全曲成片闪屏")
    mode.add_argument("--input", type=Path, help="指定试拍渲染视频")
    args = parser.parse_args()
    if args.full:
        movie = BASE / "全曲" / "成片.mp4"
        count = check_timing(movie, None, 60)
        inspect_video(movie, [0, count])
    else:
        folder = BASE / "试拍"
        review(folder, args.input or folder / "part_0001_1380.mp4")


if __name__ == "__main__":
    main()
