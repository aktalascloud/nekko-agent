"""Compare packaged studio helpers. Uses fixed synthetic tensors, no user files or weights.

Under the staged Python: python -I -B scripts/bench-frame-path.py path/to/old/diffusion path/to/new/diffusion
"""
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch


def measure(folder):
    sys.path.insert(0, str(folder.resolve()))
    start = time.perf_counter()
    import studio
    studio.plan(dict(kind='sfx', text='rain'))
    start_ms = (time.perf_counter() - start) * 1000
    import moss
    from moss import np, Image

    rng = np.random.default_rng(42)
    raw = [rng.uniform(-1, 1, (1, 3, n, 480, 832)).astype('float32') for n in (1, 4, 4, 4)]
    with tempfile.TemporaryDirectory() as tmp, patch.object(studio, 'emit'), patch.object(studio, 'model'), \
         patch.object(studio, 'session') as model:
        work = Path(tmp)
        np.save(work/'raw.npy', rng.normal(size=(1, 48, 4, 30, 52)).astype('float32'))
        model.return_value.run.side_effect = [[group] for group in raw]
        start = time.perf_counter()
        state = studio.decode(work, 13, None)
        if (work/'0.png').exists():
            images = []
            for i in range(13):
                with Image.open(work/f'{i}.png') as frame:
                    images.append(frame.convert('RGB'))
        else:
            images = state[0]
        frame_ms = (time.perf_counter() - start) * 1000
        signature = hashlib.sha256()
        for frame in images:
            signature.update(frame.tobytes())
        written = sum(p.stat().st_size for p in work.glob('*.png'))
    tile = rng.uniform(-0.1, 1.1, (3, 1472, 2944)).astype('float32').transpose(1, 2, 0)
    samples = []
    for _ in range(5):
        start = time.perf_counter()
        image = moss.as_image(tile * 255)
        samples.append(1000 * (time.perf_counter() - start))
    signature.update(image.tobytes())
    return dict(audio_import_ms=start_ms, frame_handoff_ms=frame_ms, png_bytes=written,
                tile_ms=statistics.median(samples), sha256=signature.hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('old', type=Path)
    parser.add_argument('new', type=Path, nargs='?')
    args = parser.parse_args()
    if not args.new:
        print(json.dumps(measure(args.old)))
    else:
        results = {'old': [], 'new': []}
        for name in ('old', 'new', 'new', 'old') * 2:
            proc = subprocess.check_output([sys.executable, '-B', '-I', __file__, getattr(args, name)])
            results[name].append(json.loads(proc))
        assert len({sample['sha256'] for group in results.values() for sample in group}) == 1
        for name, rows in results.items():
            print(name, rows[0]['sha256'], {k: round(statistics.median(r[k] for r in rows), 2)
                                          for k in rows[0] if k != 'sha256'})
