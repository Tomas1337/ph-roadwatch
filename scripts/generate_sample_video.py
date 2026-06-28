import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"


def main() -> None:
    SAMPLES.mkdir(parents=True, exist_ok=True)
    output = SAMPLES / "sample_dashcam.mp4"
    command = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=s=1280x720:d=8:r=24",
        "-vf",
        (
            "drawbox=x=0:y=420:w=1280:h=300:color=0x2f3437@0.92:t=fill,"
            "drawbox=x=610:y=420:w=10:h=300:color=white@0.72:t=fill,"
            "drawbox=x=270+40*t:y=555:w=145:h=74:color=black@0.82:t=fill,"
            "drawbox=x=760-24*t:y=505:w=235:h=28:color=black@0.78:t=fill,"
            "drawbox=x=190+34*t:y=455:w=92:h=34:color=0xf5c84c@0.65:t=fill,"
            "drawbox=x=100:y=120:w=1080:h=2:color=0x93a4b7:t=fill"
        ),
        "-pix_fmt",
        "yuv420p",
        str(output),
    ]
    subprocess.run(command, check=True)
    print(output)


if __name__ == "__main__":
    main()
