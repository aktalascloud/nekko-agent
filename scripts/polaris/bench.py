"""Run isolated, serial Vulkan comparisons. Never contact external providers."""
import json, os, socket, subprocess, tempfile, time, urllib.request
from pathlib import Path

def bench(exe, kv, mtp, context):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = str(sock.getsockname()[1])
    env = os.environ.copy()
    if kv == "turbo3":
        env.update(GGML_VK_ALLOW_GRAPHICS_QUEUE="1", GGML_VK_POLARIS_SAFE="1",
                   GGML_VK_SINGLE_SYNC="1", GGML_VK_BATCHED_SUBMITS="1",
                   GGML_VK_MAX_NODES_PER_SUBMIT="512")
    root = Path(os.getenv("NEKKO_MODELS", "C:/AI/MODELS")) / "text"
    model = root / "NeoHorse-1-9B-GSQ-RCO-IQ4_XS.gguf"
    aux = Path(os.getenv("NEKKO_AUX", root / "NeoHorse-Polaris"))
    args = [exe, "--no-webui", "--jinja", "-m", model, "--mmproj", aux / "Qwen3.5-9B.mmproj-Q8_0.gguf",
            "--no-mmproj-offload", "-a", "nekko-atomic", "--host", "127.0.0.1", "--port", port,
            "-ngl", "99", "-t", "12", "-b", "512", "-ub", "128", "--device", "Vulkan0",
            "-kvu", "-fa", "on", "-np", "1", "-c", str(context), "-ctk", kv, "-ctv", kv, "--fit", "off"]
    if mtp:
        args += ["--model-draft", aux / "NeoHorse-Cyrillic-Q4.gguf", "--spec-type", "draft-mtp",
                 "--spec-draft-n-max", "2", "--spec-draft-p-min", "0.82"]
    url = "http://127.0.0.1:" + port
    print(exe, kv, mtp, context, flush=True)
    with tempfile.TemporaryFile() as log:
        p = subprocess.Popen(args, env=env, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            for _ in range(150):
                if p.poll() is not None:
                    raise RuntimeError("startup")
                try:
                    with urllib.request.urlopen(url+"/health", timeout=2):
                        break
                except OSError:
                    time.sleep(1)
            else:
                raise TimeoutError("startup")
            count = seconds = accepted = total = 0
            for i, prompt in enumerate(["Привет", "Опиши зимний лес тремя предложениями.",
                                        "Объясни, как работает радуга.", "Напиши функцию Python для поиска повторов в списке."]):
                body = dict(model="nekko-atomic", messages=[dict(role="user", content=prompt)], temperature=0,
                            seed=777, max_tokens=72 if i else 8, chat_template_kwargs=dict(enable_thinking=False))
                req = urllib.request.Request(url+"/v1/chat/completions", json.dumps(body).encode(), {"Content-Type":"application/json"})
                with urllib.request.urlopen(req, timeout=150) as res:
                    data = json.load(res)
                t = data["timings"]
                assert data["choices"][0]["message"]["content"].strip()
                print(data["choices"][0]["message"]["content"][:42], t["predicted_n"], round(t["predicted_per_second"],2), flush=True)
                if i:
                    count += t["predicted_n"] - 1
                    seconds += t["predicted_ms"]/1000
                    accepted += t.get("draft_n_accepted",0)
                    total += t.get("draft_n",0)
            print(count, round(seconds,3), round(count/seconds,2), accepted, total, flush=True)
        finally:
            if p.poll() is None:
                p.terminate()
            p.wait(20)
            log.seek(0)
            lines = log.read().decode(errors="replace").splitlines()
            print(*[s for s in lines if "offloaded" in s or "Vulkan0:" in s][:4], sep="\n")
            if any("failed to load" in line or "error" in line.lower() for line in lines):
                print(*lines[-10:], sep="\n")

if __name__ == "__main__":
    failed = False
    for key, kv, mtp, ctx in [("LLAMA_STOCK","q8_0",False,8192), ("LLAMA_POLARIS","turbo3",False,8192),
                              ("LLAMA_POLARIS","turbo3",True,8192), ("LLAMA_POLARIS","turbo3",False,131072), ("LLAMA_POLARIS","turbo3",True,65536),
                              ("LLAMA_POLARIS","turbo3",True,131072)]:
        try:
            bench(os.environ[key],kv,mtp,ctx)
        except Exception as e:
            print(repr(e), flush=True)
            failed = True
    raise SystemExit(int(failed))
