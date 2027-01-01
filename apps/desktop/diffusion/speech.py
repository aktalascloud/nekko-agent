"""Tiny Vanya F1. Local ONNX worker for read-aloud, voice turns and Studio."""
import base64
import io
import json
import math
import os
from pathlib import Path
import sys
import wave

ROOT = Path(os.environ.get("NEKKO_MODELS", "C:/AI/MODELS")) / "audio/tts/tiny-vanya"


def load():
    sys.path.insert(0, str(ROOT / "packages"))
    from tiny_vanya.onnx_infer import Speech
    return Speech(ROOT / "f1.onnx", threads=4)


def setting(job, key, default, low, high):
    v = job.get(key, default)
    if type(v) not in (int, float) or not math.isfinite(v):
        raise ValueError(key)
    return min(high, max(low, v))


def synth(engine, job):
    import numpy as np
    text = job["text"].strip()
    if not 0 < len(text) <= 2000:
        raise ValueError("Invalid speech length")
    audio = engine.speak(text, "F1", speed=setting(job, "speed", 1.2, .75, 1.5),
                         pitch_range=setting(job, "pitch_range", 1, 0, 2),
                         pitch_shift=setting(job, "pitch_shift", -.173, -.4, .4))
    if not audio.size or not np.isfinite(audio).all():
        raise ValueError("Invalid audio")
    result = io.BytesIO()
    with wave.open(result, "wb") as wav:
        wav.setparams((1, 2, engine.config["sample_rate"], 0, "NONE", ""))
        wav.writeframes(np.rint(np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
    return result.getvalue()


if __name__ == "__main__":
    engine = load()
    if len(sys.argv) == 2:
        Path(sys.argv[1]).write_bytes(synth(engine, json.load(sys.stdin)))
    else:
        for line in sys.stdin:
            job = {}
            try:
                job = json.loads(line)
                if job.get("warm"):
                    engine.speak("Да.", "F1")
                    continue
                data = synth(engine, job)
                print(json.dumps(dict(wav=base64.b64encode(data).decode("ascii"))), flush=True)
            except Exception:
                if not isinstance(job, dict) or not job.get("warm"):
                    print(json.dumps(dict(error="Tiny Vanya F1")), flush=True)
