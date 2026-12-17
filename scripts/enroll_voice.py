import argparse
import subprocess
from pathlib import Path

import imageio_ffmpeg


def convert(source, target, *options):
    subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-v",
            "error",
            "-nostdin",
            "-n",
            "-i",
            str(source),
            "-ac",
            "1",
            *options,
            str(target),
        ],
        check=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("source", type=Path)
    p.add_argument("--start", type=float, default=1)
    p.add_argument("--authorized", required=True, action="store_true")
    args = p.parse_args()
    Path("voices").mkdir(mode=0o700, exist_ok=True)
    convert(
        args.source,
        "voices/reference.wav",
        "-ss",
        str(args.start),
        "-t",
        "12",
        "-ar",
        "24000",
        "-c:a",
        "pcm_s16le",
    )
