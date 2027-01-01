"""Fetch one or more verified groups from the Nekko AIO catalogue. Python 3.11+."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import tempfile
from urllib.parse import urlsplit
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile

DOCS = Path(__file__).resolve().parents[1] / 'docs'
CHUNK = 2**20


def verified(path, item):
    if path.stat().st_size != item['bytes']:
        return False
    with path.open('rb') as src:
        return hashlib.file_digest(src, 'sha256').hexdigest() == item['sha256']


def transfer(src, path, limit):
    with path.open('xb') as dst:
        while data := src.read(CHUNK):
            if dst.tell() + len(data) > limit:
                raise ValueError('Unexpected file size')
            dst.write(data)


def fetch(root, item, work, archives):
    dest = (root / item['path']).resolve()
    if not dest.is_relative_to(root) or dest == root:
        raise ValueError('Path outside the model folder')
    if dest.exists():
        if not verified(dest, item):
            raise FileExistsError(f'Local file differs. Keeping {dest}')
        return 'OK'
    if 'url' not in item:
        return 'Manual · ' + item['source']
    url = item['url']
    parts = urlsplit(url)
    if parts.scheme != 'https' or parts.hostname not in {'huggingface.co', 'github.com', 'media.githubusercontent.com'}:
        raise ValueError('Unexpected source')
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp) / 'model'
        if 'member' in item:
            if url not in archives:
                archive = work / str(len(archives))
                with urlopen(url, timeout=120) as src:
                    transfer(src, archive, 700_000_000)
                archives[url] = archive
            with ZipFile(archives[url]) as z, z.open(item['member']) as src:
                transfer(src, stage, item['bytes'])
        else:
            with urlopen(url, timeout=120) as src:
                if 'gzip' in item:
                    archive = Path(tmp) / 'model.gz'
                    transfer(src, archive, 40_000_000)
                    with archive.open('rb') as data:
                        if hashlib.file_digest(data, 'sha256').hexdigest() != item['gzip']:
                            raise ValueError('Archive checksum mismatch')
                    with gzip.open(archive) as data:
                        transfer(data, stage, item['bytes'])
                else:
                    transfer(src, stage, item['bytes'])
        if not verified(stage, item):
            raise ValueError('File checksum mismatch')
        # The publication must also fail if another process created the target during download.
        if os.name == 'nt':
            stage.rename(dest)
        else:
            os.link(stage, dest)
    return 'Saved'


def catalogue():
    data = json.loads((DOCS / 'aio-models.json').read_text(encoding='utf8'))
    expected = {p: h for h, p in (line.split('  ', 1) for line in
                (DOCS / 'aio-gpt.sha256').read_text(encoding='utf8').splitlines())}
    for group in data.values():
        for item in group['files']:
            if 'sha256' not in item:
                item['sha256'] = expected.pop(item['path'])
    if expected:
        raise ValueError('Incomplete catalogue')
    return data


def main():
    data = catalogue()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('groups', nargs='*', metavar='GROUP', help=', '.join(data))
    parser.add_argument('--all', action='store_true', help='Select all groups including third-party downloads')
    parser.add_argument('--list', action='store_true', help='List groups without network access')
    parser.add_argument('--root', default=Path('C:/AI/MODELS'), type=Path)
    opts = parser.parse_args()
    if set(opts.groups) - data.keys():
        parser.error('Choose groups from --list')
    groups = data if opts.all or not opts.groups else dict.fromkeys(opts.groups)
    if opts.list or not (opts.groups or opts.all):
        for key in groups:
            items = data[key]['files']
            size = sum(i['bytes'] for i in items)
            print(f"{key:10} {size/2**30:6.2f} GiB · {sum('url' in i for i in items)}/{len(items)} direct · {data[key]['name']}")
        return 0
    root = opts.root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    incomplete = 0
    with tempfile.TemporaryDirectory(dir=root) as folder:
        archives = {}
        for key in groups:
            for item in data[key]['files']:
                print(item['path'], flush=True)
                try:
                    status = fetch(root, item, Path(folder), archives)
                except (OSError, ValueError, BadZipFile, EOFError, RuntimeError) as error:
                    status = f'Failed · {error}'
                print('  ' + status)
                incomplete += status not in {'Saved', 'OK'}
    if 'voice' in groups:
        print('After reviewing the voice terms, run scripts/install-tiny-vanya.py with Python 3.13 at the default model root.')
    return 1 if incomplete else 0


if __name__ == '__main__':
    raise SystemExit(main())
