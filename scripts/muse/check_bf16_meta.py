"""Exercise the exported GGUF metadata through Atomic and the source HF tokenizer."""
import argparse
import json
from pathlib import Path
from struct import pack
import sys
from tempfile import TemporaryDirectory

from_export = Path(__file__).resolve().parent
sys.path.insert(0, str(from_export))
from export_bf16_meta import SOURCE, require


def run(args):
    terminal = args.atomic / "muse/terminal"
    sys.path[:0] = [str(terminal), str(terminal / "tools"), str(args.atomic / "packages")]
    if args.tokenizers:
        sys.path.append(str(args.tokenizers))
    from tokenizers import Tokenizer as HF
    from strata_tokenizer import Tokenizer
    from gguf_reader import GGUFFile
    from serve.frontend import ChatTemplate, openai_to_messages, use_family

    use_family("muse")
    with TemporaryDirectory(prefix="muse-metadata-") as folder:
        raw = args.metadata.read_bytes()
        test = Path(folder) / "metadata.gguf"
        test.write_bytes(b"GGUF" + pack("<IQ", 3, 0) + raw + bytes(32))
        md = GGUFFile(test).metadata
        require(next(iter(md)) == "general.architecture", "metadata order")
        require(not any("residual_projection" in k for k in md), "double projection")
        require(md["tokenizer.chat_template"] == (args.source / "chat_template.jinja").read_bytes().decode("utf-8"), "template")
        tokenizer = Tokenizer.from_gguf(test)
        hf = HF.from_file(str(args.source / "tokenizer.json"))
        require(hf.get_vocab_size() == len(tokenizer.tokens), "vocabulary size")
        require(all(tokenizer.tokens[idx] == token for token, idx in hf.get_vocab().items()), "vocabulary")
        if args.gguf:
            real = GGUFFile(args.gguf).metadata
            require(all(real.get(k) == v for k, v in md.items() if not k.startswith("general.")), "packed metadata")

        jinja = Path(folder) / "chat_template.jinja"
        jinja.write_text(md["tokenizer.chat_template"], encoding="utf-8", newline="\n")
        chat = ChatTemplate(jinja)
        corpus = [
            "Сколько будет 17 + 25? Верните только число.",
            "Сравните две таблицы. Сохраните результат в CSV, разделитель — запятая.",
            "Сделай сводку по задачам, пожалуйста.",
            "Ёжик, яблоко, чай, йод и е\u0308лка в лесу.",
            "Включите диктовку. Скажите «Проверка связи».",
            "Отчёт на 31.12.2026 в 22:00 по Москве.",
            "г. Санкт-Петербург, наб. канала Грибоедова, д. 1",
            "Коэффициент 3,14 в версии v0.12.1020-feravolt.2.",
            "Москва → Казань   5 120 ₽, 16.7%;\n\tвторая строка.\r\n",
            "Код Python: def f(x):\n    return x ** 2\n",
            "function fetchOne() { return 'Готово'; }",
            "[{\"role\":\"user\",\"content\":\"Где снимок?\"}]",
            " Русские заглавные буквы БВГДЖ и многоточие…",
            "👨‍💻 🚀 🇷🇺, 没有, Декабрь, Dec 26, 2026.",
            "The user's task isn't finished; we'll check.",
            "a0ar0a １２３, (123), 001000, 00000000000000000",
            "<|begin_of_text|><|start|>assistant<|message|>Привет!<|eot|>",
            "<|image_start|><|patch|><|image_end|><|eom|>",
            "",
        ]
        def exchange(name, result, value):
            return [
                dict(role="user", content="Вызови " + name),
                dict(role="assistant", content="", tool_calls=[
                    dict(id="call_1", type="function", function=dict(name=name, arguments=value))]),
                dict(role="tool", tool_call_id="call_1", content=result),
            ]
        for value in ({}, None, "", {"city":"Москва"}):
            first = exchange("weather", "Ясно", value)
            following = [dict(role="assistant", content="Ясно.")] + exchange("clock", "12:00", {})
            before = chat.render(first, reasoning_effort="low", add_generation_prompt=False)
            after = chat.render(first + following, reasoning_effort="low", add_generation_prompt=False)
            require(after.startswith(before), "history unstable")
            require('tool_output name="weather"' in before, "weather tool")
            require('tool_output name="clock"' in after[len(before):], "clock tool")
            require(first[1]["tool_calls"][0]["function"]["arguments"] == value, "modified source")
            corpus += [before, after]
        raw_calls = exchange("weather", "Ясно", json.dumps({"city":"Москва"}, ensure_ascii=False))
        raw_calls += [dict(role="assistant", content="Ясно.")] + exchange("clock", "12:00", "{}")
        normalized, tools, options = openai_to_messages({"messages":raw_calls, "reasoning_effort":"low"})
        serialized = chat.render(normalized, tools=tools, add_generation_prompt=False, **options)
        require("Москва" in serialized and 'tool_output name="clock"' in serialized
                and 'tool_output name="weather"' in serialized, "OpenAI tool order")
        corpus.append(serialized)
        total = 0
        for i, text in enumerate(corpus):
            ids = tokenizer.encode(text, True)
            expected = hf.encode(text, add_special_tokens=False).ids
            require(ids == expected, f"token mismatch at text {i}")
            require(tokenizer.decode(ids) == text, f"decode at text {i}")
            total += len(ids)
        print(len(md), "entries,", len(tokenizer.tokens), "vocabulary,", len(corpus), "texts,", total, "ids, 5 tool cases OK")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--source", type=Path, default=SOURCE)
    p.add_argument("--metadata", type=Path, default=from_export / "bf16-meta.bin")
    p.add_argument("--atomic", type=Path, required=True)
    p.add_argument("--tokenizers", type=Path, help="Optional site-packages with tokenizers")
    p.add_argument("--gguf", type=Path, help="Also verify metadata of an assembled GGUF")
    run(p.parse_args())
