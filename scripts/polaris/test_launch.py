"""Check the exact launcher command without loading model weights."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps/desktop/atomic"))
from launch import HORSE, command


class PolarisTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.model = Path(temp.name) / HORSE
        self.aux = self.model.parent / "NeoHorse-Polaris"
        self.aux.mkdir()

    def launch(self, draft="none", kv="turbo3"):
        return command(self.model, "nekko-atomic", 10101, 131072, draft, kv)

    def test_default(self):
        args = self.launch()
        self.assertEqual(args[args.index("-c")+1], "131072")
        self.assertEqual(args[args.index("--host")+1], "127.0.0.1")
        self.assertEqual(args.count("turbo3"), 2)
        self.assertNotIn("--model-draft", args)
        self.assertNotIn("--loop-adapter", args)
        self.assertIn("Vulkan0", args)

    def test_mtp(self):
        with self.assertRaises(FileNotFoundError):
            self.launch("mtp")
        (self.aux / "NeoHorse-Cyrillic-Q4.gguf").touch()
        (self.aux / "Qwen3.5-9B.mmproj-Q8_0.gguf").touch()
        args = self.launch("mtp")
        self.assertIn("--no-mmproj-offload", args)
        self.assertIn("draft-mtp", args)
        self.assertEqual(args[args.index("-c")+1], "65536")
        self.assertEqual(args[args.index("--spec-draft-n-max")+1], "2")

    def test_q8_and_other_models(self):
        self.assertIn("8192", self.launch(kv="q8_0"))
        self.model = self.model.with_name("other.gguf")
        args = self.launch("mtp")
        self.assertNotIn("draft-mtp", args)
        self.assertNotIn("turbo3", args)


if __name__ == "__main__":
    unittest.main()
