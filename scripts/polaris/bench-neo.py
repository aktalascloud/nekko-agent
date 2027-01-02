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

CALIBRATION = [
    (q + " Только ответ, без пояснений и точки.", answer)
    for q, answer in (
        ("Сколько будет 36 + 18?", "54"),
        ("Вычисли 70 - 23.", "47"),
        ("Чему равно 6 * 8?", "48"),
        ("Python: чему равно len(set([1,1,2,3]))?", "3"),
        ("Выведи результат Python: print(19 % 5)", "4"),
        ("Дано: кот, лев, лиса. Напиши второе слово.", "лев"),
        ("Сколько минут между 10:50 и 11:10?", "20"),
        ("Если все груши зелёные, а плод зелёный, обязательно ли это груша? Да или нет.", "нет"),
        ("Назови столицу Италии.", "Рим"),
        ("Что больше, 0.8 или 0.12?", "0.8"),
        ("Напиши последнее число: 7, 17, 27.", "27"),
        ("Выбери код с признаком да: X9 нет, B1 да, A5 нет.", "B1"),
    )
]


def chat_checks(request):
    def chat(prompt, seed=777, limit=32, force=False):
        result = request("v1/chat/completions", {
            "model": "neo", "messages": [{"role": "user", "content": prompt}],
            "temperature": .7, "top_k": 20, "top_p": .8, "min_p": 0,
            "presence_penalty": 1.5, "repeat_penalty": 1.0, "cache_prompt": False,
            "seed": seed, "max_tokens": limit, "ignore_eos": force,
            "chat_template_kwargs": {"enable_thinking": False},
        })
        return (result["choices"][0]["message"]["content"] or "").strip(), result["timings"]

    tasks = [("Сколько будет 17 + 25? Напиши только число.", "42")]
    tasks += [(q + " Напиши только ответ без пояснений и точки.", answer) for q, answer in CHECKS]
    texts = []
    for seed, cases in [(9001, CALIBRATION), (42, tasks), (777, tasks), (123, tasks)]:
        score = 0
        for prompt, expected in cases:
            text, _ = chat(prompt, seed, 12 if seed == 9001 else 32)
            score += text.casefold() == expected.casefold()
            texts.append(text)
        print(json.dumps(dict(seed=seed, correct=score, total=len(cases))), flush=True)
    print(json.dumps(dict(answers_sha256=hashlib.sha256(json.dumps(texts).encode()).hexdigest())), flush=True)
    for i in range(3):
        lines = [f"order {i}-{j:03d}, qty {j%9+1}, code SKU{(j*67+13)%997:03d}" for j in range(128)]
        text, t = chat("\n".join(lines) + f"\nВерни только код SKU для заказа {i}-017.", limit=16)
        print(json.dumps(dict(prompt=t["prompt_n"], prefill_tps=t["prompt_per_second"],
                              correct=text == "SKU155")), flush=True)
    for force in (False, True):
        text, t = chat("Напиши длинную увлекательную историю о том, как в горах впервые выпал снег. "
                       "Пиши подробно, без заголовков, не менее тысячи слов.", limit=512, force=force)
        print(json.dumps(dict(ignore_eos=force, generated=t["predicted_n"], decode_tps=t["predicted_per_second"],
                              output_sha256=hashlib.sha256(text.encode()).hexdigest())), flush=True)


def measure(port, full, checks, reuse=False, depth_check=False):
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
    if reuse:
        # The second user turn keeps the previous document, changing only the question.
        prefix = (tokens * (2048 // len(tokens) + 1))[:2048]
        for suffix, cache in [(" Summarize.", True), (" Translate.", True), (" Translate.", False)]:
            ids = prefix + request("tokenize", {"content": suffix})["tokens"]
            answer = request("completion", {
                "prompt": ids, "n_predict": 32, "temperature": 0, "seed": 42,
                "ignore_eos": True, "cache_prompt": cache, "stream": False,
            })
            t = answer["timings"]
            print(json.dumps(dict(cache=cache, length=len(ids), processed=t["prompt_n"],
                                  prefill_ms=round(t["prompt_ms"], 2),
                                  output_sha256=hashlib.sha256(answer["content"].encode()).hexdigest())), flush=True)
    samples = [(128, 16), (2048, 128)]
    if not checks or depth_check:
        samples.append((2048, 128))
    if depth_check:
        samples.append((6144, 128))
    if full:
        samples.append((130944, 128))
    for length, count in samples:
        if checks and length == 2048:
            chat_checks(request)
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
    parser.add_argument("--depth-check", action="store_true", help="Repeat 2048 and add 6144 prompt tokens")
    parser.add_argument("--full", action="store_true", help="Also process 130944 + 128 tokens")
    parser.add_argument("--chat", action="store_true", help="Check answers and compare EOS handling")
    parser.add_argument("--reuse", action="store_true", help="Compare shared-prefix reuse against fresh prefill")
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
        measure(port, args.full, args.chat, args.reuse, args.depth_check)
    finally:
        # launch.py owns the server in a Windows job with kill-on-close.
        proc.terminate()
        proc.wait()


if __name__ == "__main__":
    main()
