"""Check the exact launcher command without loading model weights."""
from pathlib import Path
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps/desktop/atomic"))
from launch import configure_neo, NEO, configure_moe, MINI, DSPARK, T2_IQ3, command, loop_path


class PolarisTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.model = Path(temp.name) / MINI

    @patch.dict(os.environ, {}, clear=True)
    @patch("launch.adapter_usage_mib", return_value=700)
    def test_flat_precision(self, usage):
        model = self.model.with_name("NeoHorse_Precision.gguf")
        model.touch()
        projector = model.with_name("Qwen3.5-9B.mmproj-Q8_0.gguf")
        projector.touch()
        configure_neo(model)
        args = command(model, "test", 10101, 8192, "none", "q8_0")
        for flag, value in {"-m": model, "--mmproj": projector, "--load-mode": "dio", "-c": "131072",
                            "-ctk": "turbo4", "-ctv": "turbo4", "-t": "4"}.items():
            self.assertEqual(args[args.index(flag) + 1], value)
        self.assertIn("--no-mmproj-offload", args)
        self.assertEqual(os.environ["NEKKO_PREFILL_ALLOW"].count(".prefill,"), 44)

    def launch(self, draft="none", kv="turbo3"):
        return command(self.model, "nekko-atomic", 10101, 131072, draft, kv)

    @patch.dict(os.environ, {}, clear=True)
    def test_precision_hardlink_preserves_chat_id(self):
        from launch import neo_weights, PRECISION
        model = self.model.with_name(NEO)
        folder = model.parent / ".companions"
        folder.mkdir()
        weights = folder / PRECISION
        weights.touch()
        model.touch()
        self.assertEqual(neo_weights(model), model)
        model.unlink()
        model.hardlink_to(weights)
        self.assertEqual(neo_weights(model), weights)
        model.with_name("Qwen3.5-9B.mmproj-Q8_0.gguf").touch()
        args = command(model, "local/old-id", 10101, 131072, "none", "turbo4")
        self.assertEqual(args[args.index("-m")+1], weights)
        self.assertEqual(args[args.index("-a")+1], "local/old-id")
        self.assertEqual(args[args.index("-t")+1], "4")
        self.assertEqual(args[args.index("--load-mode")+1], "dio")

    def test_default(self):
        args = self.launch()
        self.assertEqual(args[args.index("-c")+1], "131072")
        self.assertEqual(args[args.index("--host")+1], "127.0.0.1")
        self.assertEqual(args.count("turbo3"), 2)
        self.assertNotIn("--model-draft", args)
        self.assertNotIn("--loop-adapter", args)
        self.assertIn("Vulkan0", args)

    @patch.dict("os.environ", {"NEKKO_DISABLE_POLARIS_MOE":"0", "NEKKO_SMALL_BATCH":"0"})
    def test_sparse_prefill(self):
        def ubatch(mode, kv):
            args = self.launch(mode, kv)
            return args[args.index("-ub")+1]
        self.model = self.model.with_name("other.gguf")
        self.assertEqual(ubatch("none", "turbo4"), "128")
        self.model = self.model.with_name(MINI)
        self.assertEqual(ubatch("none", "turbo4"), "1024")
        with patch.dict(os.environ, NEKKO_SMALL_BATCH="1"):
            self.assertEqual(ubatch("none", "turbo4"), "512")
        self.assertEqual(ubatch("t2", "turbo4"), "128")
        self.assertEqual(ubatch("none", "turbo3"), "128")
        with patch.dict("os.environ", {"NEKKO_DISABLE_POLARIS_MOE":"1"}):
            self.assertEqual(ubatch("none", "turbo4"), "128")

    @patch.dict(os.environ, NEKKO_DISABLE_MOE4="0", NEKKO_DISABLE_POLARIS_MOE="0")
    def test_moe4(self):
        configure_moe(self.model, "none", "turbo4")
        self.assertEqual(os.environ["GGML_VK_POLARIS_MOE4"], "1")
        with patch.dict(os.environ, NEKKO_DISABLE_MOE4="1"):
            configure_moe(self.model, "none", "turbo4")
            self.assertNotIn("GGML_VK_POLARIS_MOE4", os.environ)
            self.assertIn("GGML_VK_POLARIS_MOE", os.environ)
        configure_moe(self.model, "t2", "turbo4")
        self.assertNotIn("GGML_VK_POLARIS_MOE4", os.environ)
        self.assertNotIn("GGML_VK_POLARIS_MOE", os.environ)
        args = self.launch("none", "turbo4")
        self.assertEqual(args[args.index("-b")+1], args[args.index("-ub")+1])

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

    @patch.dict(os.environ, {}, clear=True)
    def test_wave64(self):
        with patch("launch.ROOT", self.model.parent):
            shaders = self.model.parent / "valight"
            shaders.mkdir()
            model = self.model.with_name(NEO)
            configure_neo(model)
            self.assertNotIn("POL_TILE", os.environ)
            for part in ("q4k", "q6k", "repack", "mm_q4k", "mm_q6k", "gdn_prep"):
                (shaders / f"valight_{part}.spv").touch()
            with patch.dict(os.environ, NEKKO_DISABLE_WAVE64="1"):
                configure_neo(model)
                self.assertNotIn("POL_TILE", os.environ)
            with patch.dict(os.environ, NEKKO_NEO_PROFILE="peak"):
                configure_neo(model)
                self.assertEqual(os.environ["NEKKO_GDN"], "1")
                self.assertEqual(os.environ["GGML_VK_IQ3_ROWS"], "4")
                self.assertEqual(os.environ["GGML_VK_VALIGHT_MM_MIN"], "48")
                self.assertEqual(os.environ["POL_W4"], "8")
                self.assertEqual(os.environ["POL_W6"], "8")
            configure_neo(model)
            self.assertEqual(os.environ["NEKKO_CHECKPOINT_TAIL"], "32")
            self.assertEqual(os.environ["POL_TILE"], "4")
            self.assertEqual(os.environ["GGML_VK_IQ3_ROWS"], "4")
            self.assertEqual(os.environ["GGML_VK_DISABLE_CODEGEN"], "1")
            self.assertEqual(os.environ["NEKKO_GDN"], "1")
            self.assertEqual(os.environ["GGML_VK_VALIGHT_GDN_LANES"], "8")
            self.assertEqual(os.environ["NEKKO_T4_PREFILL"], "1")
            self.assertNotIn("NEKKO_T4_DECODE", os.environ)
            (shaders / "neo_t4_decode.spv").touch()
            configure_neo(model)
            self.assertEqual(os.environ["NEKKO_T4_DECODE"], "1")
            self.assertEqual(os.environ["LLAMA_KV_ROWS_DISABLE"], "1")
            self.assertEqual(os.environ["NEKKO_IQ3S"], "1")
            with patch.dict(os.environ, NEKKO_NEO_PROFILE="baseline"):
                configure_neo(model)
                self.assertNotIn("NEKKO_GDN", os.environ)
                self.assertNotIn("NEKKO_T4_PREFILL", os.environ)
                self.assertNotIn("NEKKO_T4_DECODE", os.environ)
                self.assertNotIn("LLAMA_KV_ROWS_DISABLE", os.environ)
                self.assertNotIn("NEKKO_IQ3S", os.environ)
            (shaders / "valight_gdn_prep.spv").unlink()
            configure_neo(model)
            self.assertNotIn("NEKKO_GDN", os.environ)
            configure_neo(self.model.parent / "another.gguf")
            self.assertNotIn("NEKKO_T4_PREFILL", os.environ)
            self.assertNotIn("POL_W6", os.environ)

    def test_neo_legacy_daemon(self):
        model = self.model.with_name("NeoHorse_1-9B-GSQ-RCO-IQ4_XS.gguf")
        with self.assertRaises(FileNotFoundError):
            command(model, "test", 10101, 8192, "none", "q8_0")
        model.with_name("Qwen3.5-9B.mmproj-Q8_0.gguf").touch()
        args = command(model, "test", 10101, 8192, "none", "q8_0")
        self.assertIn("--no-mmproj-offload", args)
        self.assertIn("--backend-sampling", args)
        with patch.dict(os.environ, NEKKO_DISABLE_BACKEND_SAMPLING="1"):
            self.assertNotIn("--backend-sampling", command(model, "test", 10101, 8192, "none", "q8_0"))
        self.assertEqual(args[args.index("--load-mode") + 1], "dio")
        with patch.dict(os.environ, NEKKO_DISABLE_DIRECT_IO="1"):
            args = command(model, "test", 10101, 8192, "none", "q8_0")
            self.assertEqual(args[args.index("--load-mode") + 1], "dio")
        self.assertEqual(args.count("turbo4"), 2)
        self.assertNotIn("draft-mtp", args)
        self.assertEqual(args[args.index("-c") + 1], "131072")
        self.assertEqual(args[args.index("-ub") + 1], "512")
        self.assertNotIn("-md", args)
        self.assertNotIn("--spec-type", command(model, "test", 10101, 8192, "mtp", "q8_0"))

    def test_dio_is_default_for_every_profile(self):
        folder = self.model.parent / "MiniCPM5-Polaris"
        folder.mkdir()
        (folder / DSPARK).touch()
        for draft in ("none", "mtp", "dspark", "t2", "t2-dspark"):
            with self.subTest(draft=draft):
                args = self.launch(draft)
                self.assertEqual(args.count("--load-mode"), 1)
                self.assertEqual(args[args.index("--load-mode") + 1], "dio")
                with patch.dict(os.environ, NEKKO_DISABLE_DIRECT_IO="1"):
                    args = self.launch(draft)
                    self.assertEqual(args[args.index("--load-mode") + 1], "dio")

    @patch.dict(os.environ, NEKKO_NEO_ORIGINAL="0")
    def test_calibrated_neo(self):
        self.model = self.model.with_name(NEO)
        proj = self.model.with_name("Qwen3.5-9B.mmproj-Q8_0.gguf")
        proj.touch()
        folder = self.model.parent / ".companions"
        folder.mkdir()
        choice = folder / "NeoHorse-active.txt"
        candidate = folder / "NeoHorse-EO.gguf"
        candidate.touch()
        original = self.launch()
        self.assertEqual(original[original.index("-m")+1], self.model)
        choice.write_text(candidate.name, encoding="utf-8-sig")
        loaded = self.launch()
        self.assertEqual(loaded[loaded.index("-m")+1], candidate)
        self.assertEqual(loaded[loaded.index("--mmproj")+1], proj)
        self.assertEqual(loaded[loaded.index("-c")+1], "131072")
        with patch.dict(os.environ, NEKKO_NEO_ORIGINAL="1"):
            self.assertEqual(self.launch(), original)
        choice.write_text("../NeoHorse-EO.gguf", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.launch()
        choice.write_text("NeoHorse-Fit.gguf", encoding="utf-8")
        with self.assertRaises(FileNotFoundError):
            self.launch()

    @patch.dict(os.environ, {"GGML_VK_SINGLE_SYNC":"1"}, clear=True)
    def test_fast_profile(self):
        self.model = self.model.with_name(NEO)
        self.model.with_name("Qwen3.5-9B.mmproj-Q8_0.gguf").touch()
        folder = self.model.parent / ".companions"
        folder.mkdir()
        (folder / "NeoHorse-Fast.gguf").touch()
        (folder / "NeoHorse-active.txt").write_text("NeoHorse-Fast.gguf", encoding="utf8")
        with patch("launch.ROOT", self.model.parent):
            shaders = self.model.parent / "valight"
            shaders.mkdir()
            for part in ("q4k", "q6k", "repack", "mm_q4k", "mm_q6k"):
                (shaders / f"valight_{part}.spv").touch()
            with patch.dict(os.environ, NEKKO_DISABLE_FAST_TUNING="1"):
                configure_neo(self.model)
                self.assertEqual(os.environ["POL_W4"], "8")
                self.assertIn("--backend-sampling", self.launch())
            configure_neo(self.model)
            args = self.launch()
            self.assertEqual(args[args.index("-t")+1], "4")
            self.assertNotIn("--backend-sampling", args)
            self.assertEqual(os.environ["POL_W4"], "4")
            self.assertEqual(os.environ["POL_W6"], "8")
            self.assertEqual(os.environ["NEKKO_SPARSE_PENALTIES"], "1")
            self.assertEqual(os.environ["GGML_VK_MAX_NODES_PER_SUBMIT"], "1024")
            self.assertNotIn("GGML_VK_SINGLE_SYNC", os.environ)

    @patch.dict(os.environ, {}, clear=True)
    @patch("launch._adapter_pdh_mib", return_value=1650)
    @patch("launch._adapter_cim_mib", side_effect=[1740, None])
    def test_adapter_counter_fallback(self, cim, pdh):
        from launch import adapter_usage_mib
        self.assertEqual(adapter_usage_mib(), 1740)
        pdh.assert_not_called()
        self.assertEqual(adapter_usage_mib(), 1650)
        pdh.assert_called_once()

    @patch("launch.adapter_usage_mib")
    def test_precision_budget(self, usage):
        self.model = self.model.with_name(NEO)
        self.model.with_name("Qwen3.5-9B.mmproj-Q8_0.gguf").touch()
        folder = self.model.parent / ".companions"
        folder.mkdir()
        weights = folder / "NeoHorse-Precision.gguf"
        weights.touch()
        (folder / "NeoHorse-active.txt").write_text(weights.name, encoding="utf8")
        args = self.launch()
        self.assertEqual(args[args.index("-m")+1], weights)
        self.assertEqual(args[args.index("-c")+1], "131072")
        self.assertEqual(args[args.index("-t")+1], "4")
        self.assertIn("--no-mmproj-offload", args)
        self.assertNotIn("--backend-sampling", args)
        for used, count, cap in [(3000, 0, 0), (2292, 0, 352), (2291, 8, 256), (1872, 8, 672),
                                 (1871, 8, 672), (1817, 8, 720), (1662, 8, 880), (1661, 44, 256),
                                 (1655, 44, 256), (873, 44, 1024), (None, 0, 0), (0, 0, 0)]:
            with self.subTest(usage=used):
                usage.return_value = used
                configure_neo(self.model)
                allowed = os.getenv("NEKKO_PREFILL_ALLOW")
                self.assertEqual(os.getenv("NEKKO_PRECISE_PREFILL"), "1" if count else None)
                self.assertEqual(allowed[0], ",")
                self.assertEqual(allowed[-1], ",")
                self.assertEqual(len(set(allowed.split(",")) - {""}), count)
                for key in ("GGML_VK_FORCE_MAX_BUFFER_SIZE", "GGML_VK_SUBALLOCATION_BLOCK_SIZE"):
                    self.assertNotIn(key, os.environ)
                self.assertEqual(os.getenv("NEKKO_T4_SCRATCH_MIB"), str(cap))
        with patch("launch.ROOT", self.model.parent):
            shaders = self.model.parent / "valight"
            shaders.mkdir()
            for part in ("q4k", "q6k", "repack", "mm_q4k", "mm_q6k"):
                (shaders / f"valight_{part}.spv").touch()
            usage.return_value = 920
            configure_neo(self.model)
            self.assertEqual(os.environ["GGML_VK_IQ3_ROWS"], "8")
            self.assertEqual(os.environ["POL_TILE"], "6")
            self.assertEqual(os.environ["NEKKO_ALIGN_TAIL"], "1")
            self.assertIn(",blk.4.attn_qkv.prefill,", os.environ["NEKKO_PREFILL_ALLOW"])
            self.assertNotIn(",blk.10.attn_qkv.prefill,", os.environ["NEKKO_PREFILL_ALLOW"])
        usage.return_value = 500
        with patch.dict(os.environ, NEKKO_DISABLE_PRECISE_PREFILL="1"):
            configure_neo(self.model)
            self.assertEqual(os.environ["NEKKO_PREFILL_ALLOW"], ",")
            self.assertNotIn("NEKKO_PRECISE_PREFILL", os.environ)
        configure_neo(self.model)
        configure_neo(self.model, self.model)
        self.assertNotIn("NEKKO_PREFILL_ALLOW", os.environ)
        self.assertNotIn("NEKKO_PRECISE_PREFILL", os.environ)
        self.assertNotIn("NEKKO_T4_SCRATCH_MIB", os.environ)
        self.assertNotIn("GGML_VK_FORCE_MAX_BUFFER_SIZE", os.environ)
        self.assertNotIn("GGML_VK_SUBALLOCATION_BLOCK_SIZE", os.environ)

    def test_q8_and_other_models(self):
        self.model = self.model.with_name("other.gguf")
        args = self.launch("mtp")
        self.assertIn("8192", args)
        self.assertEqual(args[args.index("--load-mode") + 1], "dio")
        self.assertNotIn("--backend-sampling", args)
        self.assertNotIn("draft-mtp", args)
        self.assertNotIn("turbo3", args)


if __name__ == "__main__":
    unittest.main()
