"""Install the external female Tiny Vanya voice for FeraVolt Windows builds."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import urllib.request

REV = "4c2bd5ccae1fd397c192d4bcb2d9962a2c6acc20"
URL = "https://huggingface.co/region23/tiny-vanya/resolve/" + REV + "/"
DEST = Path("C:/AI/MODELS/audio/tts/tiny-vanya")
WHEEL = "code/tiny_vanya-0.4.14-py3-none-any.whl"
FILES = {
    "LICENSE": "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
    "LICENSE-Dialogs-OpenRAIL.md": "e136a6af001dd43a9002f20f39dd56d200afa9a6d408e28a625d90c9a0c22143",
    "NOTICE": "d3bab51d4b1f34b13a80520ce2541828a6d3550aa45c94642bbd0396904057c2",
    WHEEL: "1e73d4f4dccfb371c6f0569b7c73407d250c1a2034daef4a1b85862a68a19acd",
    "onnx/f1.json": "8c9d12916a86f21d6bc6b80b374946bf3542b1cd02f583adff68df86dfd25e22",
    "onnx/f1.onnx": "a18f51254af1ee68d73e4294764b6d4f819de4d5079a2d3beb517fd85be01dc6",
}


def verify(path, expected):
    with path.open("rb") as data:
        if hashlib.file_digest(data, "sha256").hexdigest() != expected:
            raise ValueError(f"SHA-256 mismatch for {path.name}")


def install():
    if sys.platform != "win32" or sys.version_info[:2] != (3, 13) or sys.maxsize < 2**32:
        raise SystemExit("Use Windows x64 and Python 3.13 to match the bundled runtime.")
    DEST.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=DEST.parent) as temp:
        stage = Path(temp) / "tiny-vanya"
        for name, expected in FILES.items():
            path = DEST / name
            if not path.exists():
                path = stage / name
                path.parent.mkdir(parents=True, exist_ok=True)
                with urllib.request.urlopen(URL + name, timeout=120) as response, path.open("xb") as data:
                    shutil.copyfileobj(response, data)
            verify(path, expected)
        if not (DEST / "packages").exists():
            wheel = DEST / WHEEL if (DEST / WHEEL).exists() else stage / WHEEL
            subprocess.run([sys.executable, "-m", "pip", "install", "--no-compile", "--prefer-binary",
                            "--target", str(stage / "packages"), str(wheel)], check=True)
        if not DEST.exists():
            stage.rename(DEST)
        else:
            for name in [*FILES, "packages"]:
                if (stage / name).exists():
                    (DEST / name).parent.mkdir(parents=True, exist_ok=True)
                    (stage / name).rename(DEST / name)
    print("Tiny Vanya F1", DEST)


if __name__ == "__main__":
    install()
