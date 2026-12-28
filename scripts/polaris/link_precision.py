"""Verify the two downloaded files and reuse one GGUF under the existing chat ID."""
import hashlib
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps/desktop/atomic"))
from launch import NEO, PRECISION, neo_weights


def verify(path, expected):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise SystemExit(f"SHA-256 mismatch: {path}")


def install(folder):
    companion = folder / ".companions"
    if companion.resolve().parent != folder:
        raise SystemExit("Use a local .companions directory")
    model = companion / PRECISION
    alias = folder / NEO
    verify(model, "f0d10e81493d65933e496ae3f3e8ae12c5239186790d399eef8d86f4c92ef4a2")
    verify(folder / "Qwen3.5-9B.mmproj-Q8_0.gguf",
           "6ae4061987abccb86185f3b4e2ae0e4c6375bfd3dc98c4e473eda7545877155c")
    selector = companion / "NeoHorse-active.txt"
    if selector.exists() and selector.read_text(encoding="utf-8-sig").strip() != PRECISION:
        raise SystemExit(f"Another variant is selected in {selector}")
    if alias.exists():
        if not alias.samefile(model):
            raise SystemExit(f"Existing weights preserved. Move {alias} before retrying.")
    else:
        alias.hardlink_to(model)
    if not selector.exists():
        with selector.open("x", encoding="utf-8") as out:
            out.write(PRECISION + "\n")
    if neo_weights(alias) != model:
        raise SystemExit("Check NEKKO_NEO_ORIGINAL")
    print(f"Verified Precision, CPU projector and chat alias in {folder}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: link_precision.py <text/NeoHorse-Polaris directory>")
    install(Path(sys.argv[1]).resolve(strict=True))
