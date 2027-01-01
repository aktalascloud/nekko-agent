"""Tiny Vanya F1 worker shared by local conversation, read-aloud and video."""
import base64
import io
import json
import math
import os
from pathlib import Path
import sys
import wave

ROOT = Path("C:/AI/MODELS/audio/tts/tiny-vanya")
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "atomic/packages"), str(ROOT / "packages")]

import numpy as np
from tiny_vanya.config import DEFAULT_PITCH_SHIFT, DEFAULT_SPEED
from tiny_vanya.onnx_infer import Speech


def load():
    threads = 6 if os.cpu_count() == 16 else 4
    return Speech(ROOT / "onnx/f1.onnx", threads=threads)


def number(job, key, low, high):
    value = float(job.get(key, 1))
    if not math.isfinite(value):
        raise ValueError(key)
    return min(high, max(low, value))


def synth(engine, job):
    text = job['text'].strip()
    if not 0 < len(text) <= 2000:
        raise ValueError('Недопустимая длина реплики.')
    # 1× is the author's speaking rate. Keep punctuation, stress and focus
    # marks intact so the frontend can apply the question contour.
    audio = engine.speak(text, voice='F1', speed=DEFAULT_SPEED * number(job, 'speed', .75, 1.35),
                         pitch_shift=DEFAULT_PITCH_SHIFT, pitch_range=number(job, 'intonation', .5, 1.5))
    audio = np.asarray(audio, dtype=np.float32).reshape(-1)
    if not audio.size or not np.isfinite(audio).all() or not np.any(audio):
        raise ValueError('Пустая запись.')
    out = io.BytesIO()
    with wave.open(out, 'wb') as w:
        w.setparams((1, 2, 24000, 0, 'NONE', ''))
        w.writeframes(np.rint(np.clip(audio, -1, 1) * 32767).astype('<i2').tobytes())
    return out.getvalue()


if __name__ == '__main__':
    engine = load()
    if len(sys.argv) == 2:
        Path(sys.argv[1]).write_bytes(synth(engine, json.load(sys.stdin)))
    else:
        for line in sys.stdin:
            job = {}
            try:
                job = json.loads(line)
                if job.get('warm'):
                    synth(engine, {'text': 'Готово. Ready.'})
                    continue
                data = synth(engine, job)
                print(json.dumps(dict(wav=base64.b64encode(data).decode('ascii'))), flush=True)
            except Exception:
                if not isinstance(job, dict) or not job.get('warm'):
                    print(json.dumps(dict(error='Tiny Vanya')), flush=True)
