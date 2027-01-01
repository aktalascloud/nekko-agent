"""Exercise the packaged local speech workers without a microphone or network."""
import argparse
import base64
import io
import json
from pathlib import Path
import statistics
import struct
import subprocess
import time
import wave
from contextlib import ExitStack

AUDIO = Path("C:/AI/MODELS/audio")
RU = "Привет! Какая сегодня погода в Москве?"
EN = "Good morning! What is the weather like in London today?"


def test(binary, runs, answer=None):
    with ExitStack() as stack:
        def worker(command, home):
            proc = stack.enter_context(subprocess.Popen(
                command, cwd=home, stdin=subprocess.PIPE, stdout=subprocess.PIPE))
            stack.callback(proc.kill)
            return proc

        tts = worker([binary / "atomic/python/python.exe", "-I", "-B", "-X", "utf8", "-u",
                      binary / "diffusion/speech.py"], AUDIO / "tts/tiny-vanya")
        stt = worker([binary / "nekko-tinyasr.exe"], AUDIO / "stt/tinyasr")
        assert json.loads(stt.stdout.readline())["ready"]
        tts.stdin.write(b'{"warm":true}\n')
        tts.stdin.flush()

        def synth(text, speed=1., intonation=1.):
            job = dict(text=text, speed=speed, pitch_range=intonation)
            start = time.perf_counter()
            tts.stdin.write((json.dumps(job) + "\n").encode("utf8"))
            tts.stdin.flush()
            data = base64.b64decode(json.loads(tts.stdout.readline())["wav"], validate=True)
            ms = (time.perf_counter() - start) * 1000
            with wave.open(io.BytesIO(data)) as wav:
                assert (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) == (1, 2, 24000)
                duration = wav.getnframes() / 24000
                assert .1 < duration < 30
            return data, duration, ms

        def hear(data, language=None):
            pcm = subprocess.run(["ffmpeg.exe", "-loglevel", "error", "-i", "pipe:0", "-ac", "1",
                                  "-ar", "16000", "-f", "s16le", "pipe:1"],
                                 input=data, stdout=subprocess.PIPE, check=True).stdout
            flag = {None: 0, "ru": 1 << 30, "en": 2 << 30}[language]
            stt.stdin.write(struct.pack("<I", len(pcm) | flag) + pcm)
            stt.stdin.flush()
            reply = json.loads(stt.stdout.readline())["text"]
            print("TinyASR", reply, flush=True)
            return reply.casefold()

        synth("Добрый день! Good day!")
        for text, word in ((RU, "погод"), (EN, "weather")):
            samples = [synth(text) for _ in range(runs)]
            data, duration, _ = samples[-1]
            print("F1", round(duration, 3), "s, median ms", round(statistics.median(s[2] for s in samples), 2))
            assert word in hear(data)
        assert "white" in hear(synth("Snow is white.")[0], "en")
        assert "бел" in hear(synth("Снег белый.")[0], "ru")
        if answer:
            for question, keyword, language in (
                ("Какого цвета снег? Ответь по-русски полным предложением.", "бел", "ru"),
                ("What color is snow? Answer in English in a full sentence.", "white", "en"),
            ):
                text = hear(synth(question)[0])
                response = answer(text)
                print("Muse", response[:120], flush=True)
                assert keyword in response.casefold()
                # Input is automatic. Check very short synthesized replies
                # with the explicit language selected for their output.
                assert keyword in hear(synth(response)[0], language)
        slow, fast = [synth(RU, speed=rate)[1] for rate in (.75, 1.35)]
        print("Speed .75 / 1.35, seconds", round(slow, 3), round(fast, 3))
        assert slow > fast * 1.25
        low, high = [synth(RU, intonation=amount)[0] for amount in (.5, 1.5)]
        assert low != high and len(low) == len(high)
        print("Pitch range .5 / 1.5 changes waveform at fixed duration")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path, help="Path to resources/bin")
    parser.add_argument("--runs", type=int, default=5)
    args = parser.parse_args()
    test(args.binary.resolve(strict=True), args.runs)
