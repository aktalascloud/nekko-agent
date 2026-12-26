"""Local smoke check. Use synthetic prompts and a free loopback port."""
from pathlib import Path
import argparse
import json
import socket
import subprocess
import time
import urllib.request
import urllib.error

parser = argparse.ArgumentParser()
parser.add_argument("model", type=Path)
parser.add_argument("--runtime", type=Path, default=Path("runtime/resources/bin/atomic"))
parser.add_argument("--draft", default="none")
parser.add_argument("--kv", default="turbo3")
parser.add_argument("--context", type=int, default=8192)
opt = parser.parse_args()
with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
url = f"http://127.0.0.1:{port}"
proc = subprocess.Popen([opt.runtime / "python/python.exe", "-I", "-B", "-u", opt.runtime / "launch.py",
                         "--port", str(port), "--name", "nekko-atomic", "--model", opt.model.resolve(),
                         "--draft", opt.draft, "--kv", opt.kv, "--context", str(opt.context)],
                        creationflags=subprocess.CREATE_NO_WINDOW)
try:
    start = time.monotonic()
    while proc.poll() is None and time.monotonic() - start < 240:
        try:
            with urllib.request.urlopen(url + "/health", timeout=2) as result:
                print("health", result.status, result.read()[:200], flush=True)
            break
        except OSError:
            time.sleep(.5)
    else:
        raise RuntimeError(f"Atomic did not become ready ({proc.poll()})")
    with urllib.request.urlopen(url + "/props", timeout=10) as props:
        ctx = json.load(props)["default_generation_settings"]["n_ctx"]
        print("context", ctx, flush=True)
        if opt.model.name.startswith("MiniCPM5-") and opt.context == 131072:
            assert ctx == 131072
    def query(body):
        req = urllib.request.Request(url+"/v1/chat/completions", data=json.dumps(body).encode(),
                                     headers={"Content-Type":"application/json"})
        try:
            return urllib.request.urlopen(req, timeout=160)
        except urllib.error.HTTPError as exc:
            print(exc.read()[:500])
            raise
    prompt = {"model":"nekko-atomic", "temperature":0, "chat_template_kwargs":{"enable_thinking":False}, "max_tokens":96, "stream":False,
              "messages":[{"role":"user", "content":"Сколько будет 17 + 25? Ответь только числом, без рассуждений."}]}
    with query(prompt) as result:
        response = json.load(result)
        message = response["choices"][0]["message"]
        print("reply", message.get("content"), response.get("usage"), flush=True)
        assert "42" in (message["content"] or "")
    prompt.update(stream=True, messages=[{"role":"user","content":"Write only the word Paris."}])
    with query(prompt) as result:
        stream = result.read().decode()
        assert "data: [DONE]" in stream and "Paris" in stream, stream[-400:]
        print("stream OK", flush=True)
finally:
    proc.terminate()
    proc.wait(timeout=20)
