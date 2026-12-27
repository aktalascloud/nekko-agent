"""Local, fixed-prompt Qwen4 35B A3B comparison. Never reads a user chat.

Run from the repository root with the staged Python, with no other GPU jobs.
Both GGUF sets must accept the Swift vocabulary and the same T2 adapter.
The short exact-answer tasks are a regression check, not an intelligence index.
"""
import argparse
import hashlib
import itertools
import json
import math
import os
import re
from pathlib import Path
import subprocess
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / 'vendor/atomic-engine/docs/bench-results/2026-12-20-rx6700xt-qwen4/prompts.json'
SWIFT = Path('C:/AI/MODELS/text/Swift-Qwen4')


def cases():
    for n in [4, 7, 9]:
        yield f'Сколько целых чисел от 1 до {31*n} включительно делятся на 3 или 5, но не на оба числа?', sum(
            (i % 3 == 0) != (i % 5 == 0) for i in range(1, 31*n + 1))
        yield f'How many strings of {n} binary digits have exactly 2 ones and no adjacent ones?', math.comb(n-1, 2)
        yield f'Чему равно выражение Python sum(range({n}, {n*9}, 3)[::-2])?', sum(range(n, n*9, 3)[::-2])
        yield f'Python 3: what does sum(x % {n} for x in range(1, 31) if x % 2) return?', sum(
            x % n for x in range(1, 31) if x % 2)
        yield f'Из {n+2} человек выбирают троих. Маша и Олег не могут быть в одной тройке. Сколько вариантов?', math.comb(n+2, 3)-n
        yield f'At 23:4{n} a timer starts. After {n*71} minutes, how many minutes past midnight is it?', (23*60+40+n+n*71) % 1440
        yield f'Дважды бросили обычный кубик. Сколько упорядоченных пар дали сумму {n} и различные числа?', sum(
            a != b and a+b == n for a, b in itertools.product(range(1, 7), repeat=2))
        yield f'What is the sum of the distinct prime factors of {210*n}?', 17
        yield f'Массив [5, 1, 8, 2, 3] циклически сдвинули вправо на {n} мест. Что теперь на втором месте?', [5, 1, 8, 2, 3][(1-n) % 5]
        yield f'If x starts at {n} and the update x=(2*x+3)%17 runs four times, what is x?', (16*n+45) % 17
        yield f'Периметр прямоугольника {n*8}, длина втрое больше ширины. Чему равна площадь?', 3*n*n
        yield f'Python: what is len(set("abacaba"[:{n}]) - set("ca"))?', 1


# Short bilingual control set. First letter only, with the same fixed order on both models.
CHOICES = [
    ("Python 3: (-7)//3: A) -2 B) -3 C) 2 D) 3", "B"),
    ("Python: bool([False]): A) True B) False C) None D) TypeError", "A"),
    ("JavaScript: typeof null: A) undefined B) boolean C) null D) object", "D"),
    ("Git: undo a published commit without rewriting history: A) reset B) fetch C) revert D) prune", "C"),
    ("SQL: which aggregate counts rows with a NULL in x? A) COUNT(x) B) COUNT(*) C) AVG(x) D) SUM(x)", "B"),
    ("HTTP: successful request, no content: A) 204 B) 404 C) 201 D) 304", "A"),
    ("Очередь FIFO: добавили 8, 3, 1. Что извлечём первым? A) 1 B) 3 C) 8 D) 0", "C"),
    ("Двоичный поиск в отсортированном массиве, худший случай: A) O(n²) B) O(1) C) O(n) D) O(log n)", "D"),
    ("Что из этого изменяемо в Python? A) list B) str C) bytes D) tuple", "A"),
    ("Какой адрес входит в 10.0.0.0/24? A) 10.0.1.1 B) 10.1.0.0 C) 10.0.0.72 D) 11.0.0.1", "C"),
    ("Десятичная запись 0x2F: A) 31 B) 32 C) 48 D) 47", "D"),
    ("Уберите повторы в [2, 5, 2, 5, 7]. Сумма остатков: A) 21 B) 14 C) 12 D) 7", "B"),
    ("A square has area 81. Its perimeter is A) 18 B) 32 C) 36 D) 324", "C"),
    ("Some red boxes are heavy. All heavy boxes are large. Hence: A) all red boxes are large B) some large boxes are red C) no large box is red D) all large boxes are red", "B"),
    ("A meeting starts Monday 23:40 and lasts 50 min. End? A) Tuesday 00:30 B) Monday 00:30 C) Tuesday 01:30 D) Tuesday 00:10", "A"),
    ("A fair die is rolled twice. P(sum is 7)? A) 1/3 B) 1/12 C) 1/36 D) 1/6", "D"),
    ("Four people each shake hands once with each other. How many handshakes? A) 4 B) 8 C) 6 D) 12", "C"),
    ("Which fraction is smallest? A) 2/7 B) 1/3 C) 5/12 D) 3/8", "A"),
    ("Из 80 после скидки 25% и наценки 25% получим A) 80 B) 60 C) 85 D) 75", "D"),
    ("У Анны две сестры и брат. Сколько сестёр у брата Анны? A) 2 B) 3 C) 1 D) 4", "B"),
    ("В слове «параллель» сколько букв л? A) 2 B) 3 C) 1 D) 4", "B"),
    ("Все чайки — птицы. Никто из птиц не рыба. Какое утверждение верно? A) все рыбы — чайки B) чайки — рыбы C) птиц нет D) ни одна чайка не рыба", "D"),
    ("Секундная стрелка за 15 секунд проходит A) 90° B) 15° C) 60° D) 180°", "A"),
    ("В пачке 480 листов. Израсходовали 3/8 пачки. Осталось A) 180 B) 360 C) 300 D) 240", "C"),
]


def run(options):
    runtime = options.runtime.resolve()
    sys.path[:0] = [str(runtime / d) for d in ('terminal/tools', 'packages')]
    from strata_tokenizer import Tokenizer
    tok = Tokenizer.from_gguf(options.model)
    prompts = json.loads(FIXTURE.read_bytes())
    header, footer = prompts['warmup'][:16], prompts['warmup'][-7:]
    assert footer == [248046, 198, 248045, 74455, 198, 248068, 248069]
    vocab = SWIFT / 'draft-vocab-cyrillic.bin'
    cmd = [str(runtime/'bin/strata-poly.exe'), '--serve', '--model', str(options.model.resolve()),
           '--max-context', '131072', '--threads', '8', '--kv', 'q8_0', '--lookup', '0',
           '--vram-reserve-mib', '660', '--qwen4-mtp', '--window', str(options.window),
           '--draft-vocab-file', str(vocab), '--loop-adapter', str(SWIFT / 'default_t2'),
           '--loop-passes', '2', '--prompt-batch', '2048', '--stage-ring', '1', '--stage-next', '1']
    if options.slots or options.prefix:
        cmd.extend(['--conversation-cache-slots', '10', '--conversation-cache-min-tokens', '512'])
    if options.prefix:
        cmd.extend(['--shared-prefix-mib', '768', '--radix-prefix'])
    env = dict(os.environ, STRATA_PLE_THREADS='8', HIP_VISIBLE_DEVICES='0', STRATA_IQ3S_BMI2='1',
               STRATA_EXPERIMENT_IQ3S_ROWS='1', STRATA_HIP_IQ3S_CACHE='1',
               STRATA_QWEN4_BELL='1', STRATA_POLY_BELL_MULTI='1')
    kwargs = dict(stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding='utf8', errors='replace',
                  cwd=runtime/'bin', env=env, creationflags=subprocess.CREATE_NO_WINDOW)
    with subprocess.Popen(cmd, **kwargs) as worker:
        timer = threading.Timer(600, worker.kill)
        timer.start()
        try:
            def read():
                row = worker.stdout.readline().split()
                if not row or row[0] == 'ERR':
                    raise RuntimeError(row or worker.poll())
                return row

            row = read()
            while row[0] == 'INFO':
                row = read()
            assert row[:2] == ['READY', '131072'], row

            def generate(ids, length, at=0):
                marker = f' prefix_at={at}' if options.prefix and at else ''
                print('GEN', length, 'temperature=0 top_k=1 seed=42'+marker, ','.join(map(str, ids)),
                      file=worker.stdin, flush=True)
                tokens = []
                while True:
                    row = read()
                    if row[0] == 'T':
                        tokens.append(int(row[1]))
                    if row[0] == 'DONE':
                        break
                assert int(row[1]) == len(tokens) and int(row[2]) == len(ids) and float(row[4]) > 0
                if at:
                    print('PREFIX', at, row[3], row[8], tok.decode(tokens)[:25], flush=True)
                return tokens, float(row[4]), int(row[6]), int(row[7])

            generate(prompts.pop('warmup'), 48)
            for rep in range(options.repeats):
                total = ms = hits = drafts = 0
                digest = hashlib.sha256()
                for ids in prompts.values():
                    out, elapsed, accepted, offered = generate(ids, 128)
                    total += len(out)
                    ms += elapsed
                    hits += accepted
                    drafts += offered
                    digest.update(str(out).encode())
                assert drafts
                print('SPEED', rep, total, round(ms, 2), round(1000*total/ms, 3), hits, drafts,
                      digest.hexdigest()[:12], flush=True)
            if options.branches:
                # Cycle through five workspaces to exceed the four conversation slots.
                for index, branch in enumerate('ABCDEABCDE'):
                    context = ('Reference list ' + branch + ': ' + ', '.join(str(x) for x in range(192)) + '. ')
                    prefix = header[:3] + tok.encode(context) + header[3:13]
                    ids = prefix + header[13:] + tok.encode(f'{index}. Сколько будет 6 * 7? Ответь числом.') + footer
                    generate(ids, 12, len(prefix))
            if options.choices:
                right = 0
                for question, key in CHOICES:
                    ids = header + tok.encode(question + ' Reply A, B, C or D only.') + footer
                    out, _, _, _ = generate(ids, 12)
                    answer = tok.decode(out).strip().lstrip('*')
                    right += bool(re.match(key + r'(?=\W|$)', answer))
                print('CHOICES', right, len(CHOICES), flush=True)
            if options.quality:
                passed, numeric = [], []
                for i, (question, key) in enumerate(cases()):
                    instruction = 'Ответьте только целым числом.' if question[0] >= 'А' else 'Reply with just the integer.'
                    ids = header + tok.encode(question + ' ' + instruction) + footer
                    out, _, _, _ = generate(ids, 96)
                    value = tok.decode(out).split('<|im_end|>')[0].strip()
                    passed.append(value == str(key))
                    # Score a standalone integer on the first line separately from strict formatting.
                    first = value.splitlines()[0] if value else ''
                    match = re.fullmatch(r'(?:\*\*(\d+)\*\*|(\d+))', first)
                    numeric.append(bool(match and (match[1] or match[2]) == str(key)))
                    print('TASK', i+1, key, repr(value[:40]), passed[-1], flush=True)
                print('SCORE', sum(passed), len(passed), 'FIRST_LINE', sum(numeric), flush=True)
        finally:
            timer.cancel()
            worker.terminate()
            worker.wait(timeout=20)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model', type=Path)
    parser.add_argument('--runtime', type=Path, default=ROOT/'target/release/atomic')
    parser.add_argument('--window', type=int, choices=range(2, 6), default=3)
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--choices', action='store_true')
    parser.add_argument('--quality', action='store_true')
    parser.add_argument('--branches', action='store_true')
    parser.add_argument('--slots', action='store_true')
    parser.add_argument('--prefix', action='store_true')
    run(parser.parse_args())
