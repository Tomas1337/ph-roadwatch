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
        "color=c=0x5d6670:s=1280x720:d=8:r=24",
        "-vf",
        (
            "drawbox=x=0:y=420:w=1280:h=300:color=0x2f3437:t=fill,"
            "drawbox=x=610:y=420:w=10:h=300:color=white@0.7:t=fill,"
            "drawbox=x=420:y=560:w=130:h=70:color=black@0.85:t=fill,"
            "drawbox=x=760:y=510:w=220:h=24:color=black@0.75:t=fill,"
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

