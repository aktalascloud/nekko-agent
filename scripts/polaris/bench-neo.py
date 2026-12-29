"""Run an isolated 128K NeoHorse Precision benchmark through the Polaris launcher."""
import argparse
import hashlib
import json
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request


def measure(port, full):
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def request(path, payload):
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/{path}", json.dumps(payload).encode(),
            {"Content-Type": "application/json"},
        )
        with client.open(req, timeout=7200) as response:
            return json.load(response)

    tokens = request("tokenize", {"content": (
        " Для проверки скорости обработки длинного контекста измеряем время вычислений на видеокарте."
        " The quick brown fox jumps over the lazy dog. 12345."
    )})["tokens"]
    samples = [(128, 16), (2048, 128), (2048, 128)]
    if full:
        samples.append((130944, 128))
    for length, count in samples:
        ids = (tokens * (length // len(tokens) + 1))[:length]
        result = request("completion", {
            "prompt": ids, "n_predict": count, "seed": 42, "temperature": 0,
            "cache_prompt": False, "ignore_eos": True, "stream": False,
        })
        stats = result["timings"]
        if stats["prompt_n"] != length or stats["predicted_n"] != count:
            raise RuntimeError(f"Unexpected token counts: {stats}")
        print(json.dumps({
            "prompt": length, "generated": count,
            "prefill_tps": round(stats["prompt_per_second"], 2),
            "decode_tps": round(stats["predicted_per_second"], 2),
            "output_sha256": hashlib.sha256(result["content"].encode()).hexdigest(),
        }), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", type=Path, help="Directory containing launch.py and bin/")
    parser.add_argument("model", type=Path, help="Path to NeoHorse_Precision.gguf")
    parser.add_argument("--full", action="store_true", help="Also process 130944 + 128 tokens")
    args = parser.parse_args()
    model = args.model.resolve(strict=True)
    if model.name != "NeoHorse_Precision.gguf":
        parser.error("Expected NeoHorse_Precision.gguf")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    proc = subprocess.Popen([
        sys.executable, "-B", args.runtime.resolve(strict=True) / "launch.py",
        "--model", model, "--name", "neo", "--port", str(port),
        "--kv", "turbo4", "--context", "131072",
    ])
    try:
        client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        for _ in range(240):
            if proc.poll() is not None:
                raise RuntimeError(f"Launcher exited with {proc.returncode}")
            try:
                with client.open(f"http://127.0.0.1:{port}/health", timeout=3) as response:
                    if json.load(response)["status"] == "ok":
                        break
            except (urllib.error.URLError, TimeoutError):
                pass
            time.sleep(1)
        else:
            raise TimeoutError("Server failed to become ready")
        measure(port, args.full)
    finally:
        # launch.py owns the server in a Windows job with kill-on-close.
        proc.terminate()
        proc.wait()


if __name__ == "__main__":
    main()
