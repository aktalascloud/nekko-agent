"""RX 580 hardware check. Compare one, two and four K/V head groups on identical input."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import urllib.request


def post(url, route, **payload):
    request = urllib.request.Request(url + route, json.dumps(payload).encode(),
                                     {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=360) as response:
        return json.load(response)


def run(launch, model, limit):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    env = dict(os.environ, NEKKO_TRACE_KV="1", NEKKO_T4_SCRATCH_MIB=str(limit))
    args = launch.command(model, "test", port, 131072, "none", "turbo4") + ["-lv", "4"]
    with tempfile.TemporaryFile() as log:
        proc = subprocess.Popen(args, env=env, stdout=log, stderr=log,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            for _ in range(300):
                if proc.poll() is not None:
                    raise RuntimeError(f"Server stopped with exit code {proc.returncode}")
                try:
                    with urllib.request.urlopen(url + "/health", timeout=2):
                        break
                except OSError:
                    time.sleep(0.5)
            else:
                raise TimeoutError("Server startup")
            rows = "".join(f"Bin {i} contains {(i * 29 + 7) % 593} bolts.\n" for i in range(800))
            ids = post(url, "/tokenize", content=rows, add_special=True)["tokens"][:6080]
            result = post(url, "/completion", prompt=ids, n_predict=64, ignore_eos=True,
                          temperature=0, seed=777, cache_prompt=False, return_tokens=True)
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=15)
        log.seek(0)
        trace = log.read()
    if f"Turbo4 expansion cap {limit} MiB".encode() not in trace:
        raise RuntimeError([line for line in trace.splitlines() if b"Polaris" in line or b"T4 n=" in line][-6:])
    for group in (2, 4):
        assert (f"Turbo4 {group} parts".encode() in trace) == (limit == 16)
    assert result["timings"]["prompt_n"] == 6080 and len(result["tokens"]) == 64
    return result["tokens"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", type=Path, help="Path to resources/bin/atomic")
    parser.add_argument("model", type=Path, help="Path to the primary NeoHorse GGUF")
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location("launch", args.runtime / "launch.py")
    launch = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launch)
    launch.configure_neo(args.model)
    whole = run(launch, args.model, 64)
    sliced = run(launch, args.model, 16)
    if whole != sliced:
        raise RuntimeError("Generated tokens differ across head groups")
    print("Turbo4 prefill OK, matched 64 generated tokens on 6080 input tokens")
