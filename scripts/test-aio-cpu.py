"""Start the packaged daemon with an isolated profile, check local RU/EN inference."""
import argparse
import base64
import json
import math
import os
from pathlib import Path
import secrets
import socket
import statistics
import subprocess
import tempfile
import time
import urllib.request


def media_turns(api, photos, output):
    """Use two supplied PNG fixtures in a fresh local chat, then animate the last result."""
    frames = ['data:image/png;base64,' + base64.b64encode(p.read_bytes()).decode() for p in photos]
    assert all(frame.startswith('data:image/png;base64,iVBOR') for frame in frames)
    chat = api('session:create')
    output.mkdir(exist_ok=False)
    for name, prompt, attachments in [
        ('background', 'Объедини фото. Человек с первого, фон со второго.', frames),
        ('edit', 'Измени цвет шарфа на ярко-красный. Сохрани фон, позу и пальто.', frames[:1]),
        ('animate', 'Оживи последнее фото на 1 секунду без звука. Вертикальное видео, лёгкий ветер шевелит цветы.', []),
        ('generate', 'Создай фото кошки на подоконнике в утреннем свете.', []),
    ]:
        action = 'combine' if name == 'background' else name
        video = action == 'animate'
        model = 'studio/wan22' if video else 'moss/Juggernaut-MOSS-Turbo-v2-Q8_0-LSQ'
        params = dict(modelId=model, width=832 if video else 544, height=512 if video else 816,
                      cfgScale=1, steps=4 if video else 8, seed=281238)
        if action == 'generate':
            params.update(width=736, height=1104, enable_hr=True, upscale4x=True)
        opts = dict(sessionId=chat['id'], prompt=prompt, localAction=action, params=params)
        if attachments:
            opts['images'] = attachments
        start = time.perf_counter()
        print('Starting', action, flush=True)
        api('chat:generateImage', opts)
        updated = api('session:get', chat['id'], {'pictures': 'inline'})
        assert all(updated.get(k) == chat.get(k) for k in ('chatType', 'modelId', 'imageParams'))
        sent, reply = updated['messages'][-2:]
        assert sent['role'] == 'user' and sent['content'] == prompt
        assert reply['role'] == 'assistant', reply.get('content', '')[:250]
        if video:
            value = reply.get('localMedia', {}).get('data', '')
            assert value.startswith(('data:video/mp4;base64,', 'nekko-film:')), reply.get('content', '')[:250]
            if value.startswith('data:'):
                (output / 'animate.mp4').write_bytes(base64.b64decode(value.split(',', 1)[1]))
        else:
            assert reply.get('images'), reply.get('content', '')[:250]
            stats = reply['generated']['moss']
            print(name, stats, flush=True)
            if name == 'background':
                assert stats['combined'] == 2 and stats['matte']
            if name == 'generate':
                assert stats['upscale4x'] and (stats['width'], stats['height']) == (2944, 4416)
                assert all(k in stats['ms'] for k in ('faces', 'gater', 'clearReality'))
            listing = api('session:get', chat['id'], {'pictures': 'refs'})
            summary = next(s for s in api('sessions:summaries') if s['id'] == chat['id'])
            assert summary['imageCount'] > 0 and 'messages' not in summary
            reference = listing['messages'][-1]['images'][0]
            assert reference.startswith('nekko-blob:') and api('session:blob', reference) == reply['images'][0]
            data = base64.b64decode(reply['images'][0].split(',', 1)[1])
            assert data.startswith(b'\x89PNG') and len(data) > 10000
            (output / (name + '.png')).write_bytes(data)
        print(action, 'chat OK', round(time.perf_counter() - start, 2), 's', flush=True)


def exercise(exe, profile, mode, photos=None, output=None):
    with socket.socket() as reserve:
        reserve.bind(('127.0.0.1', 0))
        port = reserve.getsockname()[1]
    token = secrets.token_hex(32)
    secret = secrets.token_hex(32)
    (profile / 'settings.json').write_text(json.dumps({
        'engine': {'port': port, 'autoStart': True, 'apiKey': secret, 'jitLoad': True}
    }), encoding='utf8')
    if mode == 'Juggernaut':
        # Reproduce an index from the renamed installation, without using the live profile.
        legacy = 'moss/MOSS-Qizhen-V4-8steps-Q8_0-ACTCAL'
        jug = 'moss/Juggernaut-MOSS-Turbo-v2-Q8_0-LSQ'
        target = Path(os.environ.get('NEKKO_MODELS', 'C:/AI/MODELS')) / 'images' / (jug.split('/')[1] + '.gguf')
        assert target.is_file(), target
        (profile / 'models').mkdir()
        row = dict(file=str(target), id=legacy, folderId='moss', name=target.stem, architecture='moss_image',
                   quantization='Q8_0', readable=True)
        (profile / 'models/library.json').write_text(json.dumps({'models': {legacy: row}}), encoding='utf8')
        settings_path = profile / 'settings.json'
        initial = json.loads(settings_path.read_text(encoding='utf8'))
        initial.update(polarisDefaultsV1=True, agentPictureModel=legacy)
        settings_path.write_text(json.dumps(initial), encoding='utf8')
    start = time.perf_counter()
    elapsed = lambda: round((time.perf_counter() - start) * 1000)
    proc = subprocess.Popen([exe, '--config-stdin'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=1, creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        cfg = {'token': token, 'dataDir': str(profile), 'edition': 'desktop', 'autoStartEngine': True}
        proc.stdin.write((json.dumps(cfg) + '\n').encode())
        proc.stdin.flush()
        for line in proc.stdout:
            if line.startswith(b'NEKKOD_READY '):
                daemon = json.loads(line.split(maxsplit=1)[1])['port']
                break
        else:
            raise RuntimeError('Daemon stopped before ready')
        print('ready ms', elapsed(), flush=True)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        def scoped(model, decision=False):
            import base64, hashlib, hmac
            def b64(raw):
                return base64.urlsafe_b64encode(raw).decode().rstrip('=')
            name = ('nkd1.' if decision else 'nk1.') + b64(model.encode())
            return name + '.' + b64(hmac.new(secret.encode(), name.encode(), hashlib.sha256).digest())

        def post(addr, path, data, key=None):
            request = urllib.request.Request(f'http://127.0.0.1:{addr}/{path}', json.dumps(data).encode(),
                                             {'Authorization': 'Bearer ' + (key or (secret if addr == port else token)), 'Content-Type': 'application/json'})
            with opener.open(request, timeout=1800 if path.endswith('generateImage') else 180) as response:
                return json.load(response)

        def api(channel, *args):
            return post(daemon, 'api/' + channel, {'args': args})

        settings = api('settings:get')
        if mode == 'Juggernaut':
            rows = [m for m in api('engine:models') if m['id'] == jug]
            assert len(rows) == 1 and Path(rows[0]['path']).samefile(target), rows
            if not (target.parent / (legacy.split('/')[1] + '.gguf')).exists():
                assert settings['agentPictureModel'] == jug
            session_id = api('session:create')['id']
            params = dict(modelId=jug, width=256, height=256, steps=8, cfgScale=1, seed=423,
                          enable_hr=False, upscale4x=False)
            api('chat:generateImage', dict(sessionId=session_id, prompt='Blue teapot on a table',
                                          localAction='generate', params=params))
            reply = api('session:get', session_id, {'pictures': 'inline'})['messages'][-1]
            assert reply.get('images'), reply.get('content', '')[:250]
            png = base64.b64decode(reply['images'][0].split(',', 1)[1])
            assert png.startswith(b'\x89PNG') and len(png) > 10000
            print(jug, 'migration + PNG OK', len(png), flush=True)
            return
        selected = settings.get('defaultModelId', '')
        print('default', selected, 'server', settings['engine'].get('port'), flush=True)
        assert settings['defaultProviderId'] == 'nekko-engine'
        ids = [m['id'] for m in api('engine:models')]
        neo = "local/NeoHorse_Precision" if "local/NeoHorse_Precision" in ids else "local/NeoHorse-Polaris/NeoHorse_1-9B-GSQ-RCO-IQ4_XS"
        if mode == "NeoHorse" or (not mode and neo in ids):
            assert selected == neo, selected
            assert ids.count(neo) == 1
            assert sum("neohorse" in name.lower() for name in ids) == 1
            assert not any(".companions" in name or "NeoHorse-Precision" in name for name in ids)
        else:
            assert selected.startswith("local/MiniCPM5-"), selected
            assert not any("neohorse" in name.lower() for name in ids)
        assert selected in ids and any(name == 'moss/Juggernaut-MOSS-Turbo-v2-Q8_0-LSQ' for name in ids), ids
        while elapsed() < 45000:
            status = api('decide:status')
            if status.get('loaded') and status.get('embeddings') and api('engine:running'):
                break
            if 'error' in status:
                raise RuntimeError(status['error'])
            time.sleep(.1)
        else:
            raise RuntimeError(('No auto-load', status, settings.get('decisionModelDirs')))
        assert not any(secret == p.get('apiKey') for p in api('providers:list'))
        print('helpers ready ms', elapsed(), status['model'], status['ep'], status['embeddings'], flush=True)
        picker = api('models:listStatus', 'nekko-engine')
        assert not picker.get('error'), picker.get('error')
        chat_ids = [m['id'] for m in picker['models']]
        assert selected in chat_ids, chat_ids
        assert not any(any(tag in name for tag in ('moss/', 'DSpark-', 'MOSS-TE-', 'umt5-xxl-encoder-')) for name in chat_ids), chat_ids
        assert selected in [m['id'] for m in api('models:list', 'nekko-engine')]
        print('chat picker OK', selected, flush=True)
        assert status['model'] == 'laya-multilingual' and status['ep'] == 'cpu'
        assert status['precision'] == 'fp16' and status['embeddings']['precision'] == 'int8'
        assert any('laya-multilingual' in m['dir'] for m in api('decisions:models'))
        strings = ['query: Как починить автомобиль?', 'query: Where does my kitten sleep?',
                   'passage: A mechanic repairs the broken car.', 'passage: Котёнок спит в корзинке у окна.']
        body = {'model': 'multilingual-e5-small', 'input': strings}
        from urllib.error import HTTPError
        for key, path, code in [(scoped(selected), 'v1/embeddings', 403),
                                (scoped(body['model']) + 'bad', 'v1/embeddings', 401),
                                (scoped(selected), 'v1/decisions', 403),
                                (scoped('laya-multilingual', True), 'v1/embeddings', 403)]:
            try:
                post(port, path, body, key)
                raise AssertionError('Invalid scoped token was accepted')
            except HTTPError as exc:
                assert exc.code == code, exc.code
        assert settings['engine']['apiKey'] == secret
        assert any(s.get('skillId') == 'feravolt-ponytail' for s in api('skills:installed'))
        vectors = [v['embedding'] for v in post(port, 'v1/embeddings', body, scoped(body['model']))['data']]
        print('scoped API and Ponytail OK', flush=True)
        assert all(len(row) == 384 and abs(math.hypot(*row) - 1) < .001 for row in vectors)
        for i in range(2):
            scores = [sum(x*y for x, y in zip(vectors[i], p)) for p in vectors[2:]]
            print('cosines', [round(s, 4) for s in scores])
            assert scores[i] > max(.8, scores[1-i])
        times = []
        for i in range(11):
            then = time.perf_counter()
            assert len(api('decide:embed', {'input': strings[i % 2]})['data']) == 1
            times.append(1000 * (time.perf_counter() - then))
        print('E5 single median ms', round(statistics.median(times), 2))
        for text, expected in [('С карты дважды списали деньги. Верните вторую оплату.', 'billing'),
                               ('I cannot sign in. Please reset my password.', 'account')]:
            request = {'state': text, 'questions': {'team': {
                'type': 'choice', 'instructions': 'Which team should handle this request?',
                'criteria': {'account': 'Login, password and account access', 'billing': 'Payments and refunds'}
            }}}
            # Warm once, then time the same HTTP path a local client uses.
            samples = []
            key = scoped('laya-multilingual', True)
            payload = dict(request, model='laya-multilingual')
            for attempt in range(6):
                then = time.perf_counter()
                answer = post(port, 'v1/decisions', payload, key)['answers']['team']['choice']
                if attempt:
                    samples.append(1000 * (time.perf_counter() - then))
                assert answer == expected
            print('Laya', answer, 'median ms', round(statistics.median(samples), 2), flush=True)
        if mode:
            answer = post(port, 'v1/chat/completions', {
                'model': selected, 'messages': [{'role': 'user', 'content': 'Ответь одним словом: привет'}],
                'max_tokens': 24, 'temperature': 0, 'chat_template_kwargs': {'enable_thinking': False}
            }, scoped(selected))
            assert answer['choices'][0]['message']['content'].strip()
            assert api('decide:status')['loaded'] and api('decide:status')['embeddings']
            print(mode, 'chat + CPU helpers OK', answer['choices'][0]['message']['content'][:80], flush=True)
        if photos:
            media_turns(api, photos, output)
    finally:
        proc.stdin.close()
        try:
            proc.wait(timeout=25)
        except subprocess.TimeoutExpired:
            proc.terminate()
            proc.wait()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('exe', type=Path)
    chat = parser.add_mutually_exclusive_group()
    chat.add_argument('--neohorse', dest='mode', action='store_const', const='NeoHorse')
    chat.add_argument('--juggernaut', dest='mode', action='store_const', const='Juggernaut')
    chat.add_argument('--minicpm5', dest='mode', action='store_const', const='MiniCPM5')
    parser.add_argument('--media', nargs=2, type=Path, metavar=('PORTRAIT_PNG', 'SUNFLOWERS_PNG'))
    parser.add_argument('--output', type=Path, help='New folder for the media results')
    args = parser.parse_args()
    if args.media and not args.output:
        parser.error('--media needs --output')
    with tempfile.TemporaryDirectory(prefix='nekko-cpu-') as folder:
        exercise(args.exe.resolve(strict=True), Path(folder), args.mode, args.media, args.output)
