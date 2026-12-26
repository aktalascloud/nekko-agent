"""Loopback only. Compare decode speed, prompt processing and exact answers."""
import argparse, json, os, socket, subprocess, tempfile, time, urllib.request
from pathlib import Path

SPEED = ("Опиши зимний лес тремя предложениями.", "Объясни, как работает радуга.",
         "Напиши функцию Python для поиска повторов в списке.")
CHECKS = (
    ("В коробке 17 красных и 8 синих шаров. Достали 5 красных и 3 синих. Сколько осталось всего?", "17"),
    ("Дан Python: a=[1,2]; b=a; b += [3]. Чему равно len(a)?", "3"),
    ("Все лисы рыжие. Некоторые рыжие звери спят. Обязательно ли хотя бы одна лиса спит? Ответ да или нет.", "нет"),
    ("Извлеки артикул последнего оплаченного заказа. А12 оплачен, Б14 отменён, В07 оплачен, Д08 ожидает.", "В07"),
    ("Сколько минут от 23:47 до 00:16 следующего дня?", "29"),
    ("Укажи наименьшее простое число больше 90.", "97"),
    ("Верни слово «вулкан» в обратном порядке без кавычек.", "наклув"),
    ("Укажите выход Python: print(sum(x*x for x in range(5) if x%2))", "10"),
)

def run(a):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = str(s.getsockname()[1])
    base = "http://127.0.0.1:" + port
    env = dict(os.environ, GGML_VK_ALLOW_GRAPHICS_QUEUE="1", GGML_VK_POLARIS_SAFE="1",
               GGML_VK_SINGLE_SYNC="1", GGML_VK_BATCHED_SUBMITS="1", GGML_VK_MAX_NODES_PER_SUBMIT="512")
    env.pop("LLAMA_MINICPM5_LOOP_ADAPTER", None)
    if a.loop:
        env["LLAMA_MINICPM5_LOOP_ADAPTER"] = str(a.loop.resolve())
    if a.wide:
        env["GGML_VK_WIDE_IQ3"] = "1"
    if a.dspark:
        a.extra += ["--model-draft", str(a.dspark), "--spec-type", "draft-dspark",
                    "--spec-draft-n-max", str(a.steps), "--spec-draft-p-min", "0"]
    args = [a.exe, "--no-webui", "--jinja", "-m", a.model, "-a", "test", "--host", "127.0.0.1",
            "--port", port, "-ngl", "99", "-t", "12", "-b", "512", "-ub", str(a.ub),
            "--device","Vulkan0", "-kvu", "-fa", "on", "-np", "1", "-c", "131072",
            "-ctk", a.kv, "-ctv", a.kv, "--fit", "off", *a.extra]
    print(a.model.name, a.kv, a.ub, a.loop, a.wide, a.extra, flush=True)
    with tempfile.TemporaryFile() as log:
        p = subprocess.Popen(args, env=env, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            for _ in range(180):
                if p.poll() is not None:
                    raise RuntimeError("startup")
                try:
                    with urllib.request.urlopen(base+"/health", timeout=3):
                        break
                except OSError:
                    time.sleep(1)
            else:
                raise TimeoutError("startup")
            with urllib.request.urlopen(base+"/props", timeout=10) as res:
                ctx = json.load(res)["default_generation_settings"]["n_ctx"]
                print("ctx", ctx, flush=True)
                assert ctx == 131072
            def ask(prompt, count):
                body = dict(model="test", messages=[dict(role="user", content=prompt)], temperature=0,
                            seed=777, max_tokens=count, cache_prompt=False, chat_template_kwargs=dict(enable_thinking=a.reason and count>72))
                req = urllib.request.Request(base+"/v1/chat/completions", json.dumps(body).encode(), {"Content-Type":"application/json"})
                with urllib.request.urlopen(req, timeout=180) as res:
                    data = json.load(res)
                msg = data["choices"][0]["message"]
                return (msg.get("content") or "").strip(), data["timings"]
            ask("Привет", 8)
            tokens = ms = pp = pt = passed = accepted = drafted = 0
            for prompt in SPEED:
                text,t = ask(prompt,72)
                print(text[:90],t["predicted_n"],round(t["predicted_per_second"],2),flush=True)
                if not text:
                    raise RuntimeError("empty answer")
                accepted += t.get("draft_n_accepted",0)
                drafted += t.get("draft_n",0)
                tokens += t["predicted_n"] - 1
                ms += t["predicted_ms"]
                pp += t["prompt_n"]
                pt += t["prompt_ms"]
            print("decode",round(tokens*1000/ms,2),"prompt",round(pp*1000/pt,2),"accepted",accepted,"drafted",drafted,flush=True)
            for q,expected in CHECKS:
                text,_ = ask(q+" Напиши только ответ без пояснений и точки.", 512 if a.reason else 32)
                ok = text.casefold() == expected.casefold()
                print(expected,repr(text[:60]), ok, flush=True)
                passed += ok
            print("exact",passed,len(CHECKS),flush=True)
        finally:
            if p.poll() is None:
                p.terminate()
            p.wait(90)
            log.seek(0)
            lines=log.read().decode(errors="replace").splitlines()
            print(*[s for s in lines if any(w in s for w in ("offloaded","KV buffer size","model buffer size","Vulkan0:"))][:10],sep="\n")
            if any("error" in s.lower() or "failed" in s.lower() for s in lines) or len(lines)<12:
                print(*lines[-12:],sep="\n")

if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("exe",type=Path)
    parser.add_argument("model",type=Path)
    parser.add_argument("--kv",default="turbo3")
    parser.add_argument("--ub",type=int,default=128)
    parser.add_argument("--loop",type=Path)
    parser.add_argument("--dspark",type=Path)
    parser.add_argument("--steps",type=int,default=4)
    parser.add_argument("--reason", action="store_true", help="allow 512 tokens for exact-answer checks with thinking")
    parser.add_argument("--wide",action="store_true")
    opts,opts_extra=parser.parse_known_args()
    opts.extra=opts_extra
    run(opts)
