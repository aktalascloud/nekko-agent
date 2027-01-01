"""Install the separately licensed F1 pack for the Windows x64 Polaris runtime."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import urllib.request

BASE = "https://huggingface.co/region23/tiny-vanya/resolve/4c2bd5ccae1fd397c192d4bcb2d9962a2c6acc20/"
WHEEL = "tiny_vanya-0.4.14-py3-none-any.whl"
FILES = {
    "onnx/f1.onnx": "a18f51254af1ee68d73e4294764b6d4f819de4d5079a2d3beb517fd85be01dc6",
    "onnx/f1.json": "8c9d12916a86f21d6bc6b80b374946bf3542b1cd02f583adff68df86dfd25e22",
    "code/" + WHEEL: "1e73d4f4dccfb371c6f0569b7c73407d250c1a2034daef4a1b85862a68a19acd",
    "LICENSE": "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30",
    "NOTICE": "d3bab51d4b1f34b13a80520ce2541828a6d3550aa45c94642bbd0396904057c2",
    "LICENSE-Dialogs-OpenRAIL.md": "e136a6af001dd43a9002f20f39dd56d200afa9a6d408e28a625d90c9a0c22143"
}


def install():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--accept-openrail", action="store_true")
    args = parser.parse_args()
    if not args.accept_openrail:
        parser.error("Read " + BASE + "LICENSE-Dialogs-OpenRAIL.md and use --accept-openrail if you agree.")
    root = Path(os.environ.get("NEKKO_MODELS", "C:/AI/MODELS")) / "audio/tts"
    dest = root / "tiny-vanya"
    if dest.exists():
        raise SystemExit(f"Already present, no files changed: {dest}")
    root.mkdir(parents=True, exist_ok=True)
    python = Path(__file__).resolve().parents[1] / "runtime/resources/bin/atomic/python/python.exe"
    if not python.is_file():
        raise SystemExit("Run from the installed Polaris directory.")
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp) / "pack"
        stage.mkdir()
        for name, expected in FILES.items():
            target = (Path(tmp) if name.startswith("code/") else stage) / Path(name).name
            with urllib.request.urlopen(BASE + name, timeout=180) as src, target.open("xb") as out:
                digest = hashlib.sha256()
                while chunk := src.read(1024 * 1024):
                    digest.update(chunk)
                    out.write(chunk)
            if digest.hexdigest() != expected:
                raise ValueError(f"SHA-256 mismatch for {name}")
        subprocess.run(["uv", "pip", "install", "--python-version", "3.13", "--target",
                        stage / "packages", Path(tmp) / WHEEL, "onnxruntime>=1.23,<2"], check=True)
        subprocess.run([python, "-I", "-B", "-X", "utf8", "-c",
                        "from pathlib import Path; import sys; sys.path.insert(0,str(Path('packages').resolve())); "
                        "from tiny_vanya.onnx_infer import Speech; "
                        "assert Speech(Path('f1.onnx')).speak('Привет!', 'F1').size > 0"], cwd=stage, check=True)
        stage.rename(dest)
    print(dest)


if __name__ == "__main__":
    install()
