"""Validate user-provided Tiny Vanya F1 files and prepare their isolated Python environment."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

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
    # Weights, frontend and licence files come from the user's model folder.
    for name, expected in FILES.items():
        path = DEST / name
        if not path.is_file():
            raise SystemExit(f"Missing {path}. See docs/aio-gpt.md for the model revision and terms.")
        verify(path, expected)
    if not (DEST / "packages").exists():
        with tempfile.TemporaryDirectory(dir=DEST) as temp:
            packages = Path(temp) / "packages"
            subprocess.run([sys.executable, "-m", "pip", "install", "--no-compile", "--prefer-binary",
                            "--target", str(packages), str(DEST / WHEEL)], check=True)
            packages.rename(DEST / "packages")
    for filename in ("tiny_vanya/onnx_infer.py", "espeakng_loader/__init__.py"):
        if not (DEST / "packages" / filename).is_file():
            raise SystemExit(f"Missing package file {filename}. Check your Tiny Vanya environment.")
    print("Tiny Vanya F1", DEST)


if __name__ == "__main__":
    install()
