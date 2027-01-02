"""Offline contract for the Windows download catalogue and its publication boundary."""
import gzip
import hashlib
import io
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

tool = runpy.run_path(str(Path(__file__).with_name('download-aio.py')))


class CatalogueTest(unittest.TestCase):
    def test_inventory(self):
        groups = tool['catalogue']()
        rows = [item for g in groups.values() for item in g['files']]
        self.assertEqual(len(rows), len({i['path'].lower() for i in rows}))
        for item in rows:
            path = Path(item['path'])
            self.assertFalse(path.is_absolute() or '..' in path.parts)
            self.assertRegex(item['sha256'], '^[a-f0-9]{64}$')
            self.assertGreater(item['bytes'], 0)
            self.assertNotEqual('url' in item, 'source' in item)

    def test_published_sources(self):
        groups = tool['catalogue']()
        mirror = 'https://huggingface.co/FeraVolt/Nekko-AIO-Models/resolve/'
        for group in groups.values():
            for item in group['files']:
                path = item['path']
                if path.startswith('loras/DR34ML4Y'):
                    self.assertRegex(item['source'], r'^https://civitai\.com/models/')
                elif path.endswith('.whl') or path.startswith(('detailers/faces/gpen_', 'detailers/lipsync/', 'audio/sfx/t5gemma-')):
                    self.assertNotIn(mirror, item['url'])
                else:
                    revision, slash, remote = item['url'].removeprefix(mirror).partition('/')
                    self.assertRegex(revision, '^[0-9a-f]{40}$')
                    self.assertEqual(remote, path)
                    self.assertNotIn('gzip', item)
                    self.assertNotIn('member', item)

    def test_downloads(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            data = b'a small fixture'
            archive = io.BytesIO()
            with ZipFile(archive, 'w') as z:
                z.writestr('part', data)
            packed = gzip.compress(data)
            def digest(b):
                return hashlib.sha256(b).hexdigest()

            def fetch(path, raw, **extra):
                item = dict(path=path, bytes=len(data), sha256=digest(data),
                            url='https://huggingface.co/test')
                item.update(extra)
                with patch.dict(tool['fetch'].__globals__, urlopen=lambda *a, **kw: io.BytesIO(raw)):
                    return tool['fetch'](root, item, root, {})

            self.assertEqual(fetch('voice/item', data), 'Saved')
            self.assertEqual(fetch('voice/item', b''), 'OK')
            self.assertEqual(fetch('compressed', packed, gzip=digest(packed)), 'Saved')
            self.assertEqual(fetch('model', archive.getvalue(), member='part'), 'Saved')
            with self.assertRaises(ValueError):
                fetch('../sibling', data)
            with self.assertRaises(ValueError):
                fetch('broken', data.upper())
            self.assertFalse((root / 'broken').exists())
            with self.assertRaises(FileExistsError):
                fetch('model', data, sha256=digest(b'different'))
            self.assertEqual((root / 'model').read_bytes(), data)


if __name__ == '__main__':
    unittest.main()
