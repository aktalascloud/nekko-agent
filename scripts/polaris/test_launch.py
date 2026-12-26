"""Check the exact launcher command without loading model weights."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps/desktop/atomic"))
from launch import HORSE, MINI, DSPARK, T2_IQ3, command, loop_path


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

    def test_mini(self):
        self.model = self.model.with_name(MINI)
        args = self.launch("mtp")
        self.assertEqual(args[args.index("-c")+1], "131072")
        self.assertEqual(args.count("turbo3"), 2)
        self.assertNotIn("--mmproj", args)
        self.assertNotIn("--model-draft", args)
        for key, value in [("--temp","0.7"),("--top-p","0.80"),("--top-k","20"),
                           ("--min-p","0"),("--presence-penalty","1.5"),("--repeat-penalty","1.0")]:
            self.assertEqual(args[args.index(key)+1], value)

    def test_draft_and_loop_profiles(self):
        self.model = self.model.with_name(MINI)
        self.assertEqual(self.launch(kv="turbo4").count("turbo4"), 2)
        t2 = self.launch("t2", "turbo3")
        self.assertEqual(t2.count("turbo4"), 2)
        self.assertNotIn("--model-draft", t2)
        self.assertEqual(t2[t2.index("-c") + 1], "131072")
        folder = self.model.parent / "MiniCPM5-Polaris"
        folder.mkdir()
        with self.assertRaises(FileNotFoundError):
            self.launch("dspark")
        (folder / DSPARK).touch()
        for mode in ("dspark", "t2-dspark"):
            args = self.launch(mode, "turbo4")
            self.assertIn("draft-dspark", args)
            self.assertEqual(args.count("turbo3"), 4)
            self.assertIn("131072", args)
        with self.assertRaises(FileNotFoundError):
            loop_path(self.model, "t2-dspark")

    def test_reject_invalid_iq3_and_leave_dspark_alone(self):
        model = self.model.with_name(MINI)
        folder = model.parent / "MiniCPM5-Polaris"
        folder.mkdir()
        (folder / T2_IQ3).write_bytes(bytes(430656))
        with self.assertRaises(ValueError):
            loop_path(model, "t2")
        with self.assertRaises(FileNotFoundError):
            loop_path(model, "t2-dspark")
        self.assertIsNone(loop_path(model, "none"))

    def test_q8_and_other_models(self):
        self.assertIn("8192", self.launch(kv="q8_0"))
        self.model = self.model.with_name("other.gguf")
        args = self.launch("mtp")
        self.assertNotIn("draft-mtp", args)
        self.assertNotIn("turbo3", args)


if __name__ == "__main__":
    unittest.main()
