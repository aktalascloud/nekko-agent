"""Nekko's supervised loopback endpoint for llama.cpp Vulkan on Polaris."""
import argparse
import ctypes
import hashlib
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent
NEO = "NeoHorse_1-9B-GSQ-RCO-IQ4_XS.gguf"
MINI = "MiniCPM5-15B-A2.5B-abliterated-FIT-IQ3_XXS.gguf"


T2 = "minicpm5_loop_12_18_t2_spsa_v1.loopbin"
T2_IQ3 = "minicpm5_t2_iq3_quarter.loopbin"
T2_IQ3_SHA = "1d79f7b8786c28c2c4ebbdc4f95d67274b371c8071a3b4105147304c0f327a1a"
DSPARK = "MiniCPM5-15B-A2.5B-DSpark-adapt-130560.gguf"


def loop_path(model, draft):
    if model.name.lower() == MINI.lower() and draft in ("t2", "t2-dspark"):
        folder = model.parent / "MiniCPM5-Polaris"
        path = folder / T2
        expected = "534e2ef4eb1420eb578edd731b1abbccae18973db129e3600e4c9bcb7a85136f"
        if draft == "t2" and (folder / T2_IQ3).is_file():
            path, expected = folder / T2_IQ3, T2_IQ3_SHA
        if path.stat().st_size != 430656 or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("Unexpected MiniCPM5 T2 adapter")
        return path


def sparse_moe(model, draft, kv):
    return (model.name.lower() == MINI.lower() and draft == "none" and kv == "turbo4"
            and os.environ.get("NEKKO_DISABLE_POLARIS_MOE") != "1")


def neo_weights(model):
    """Keep the desktop model ID and the CPU projector next to the original."""
    if os.getenv("NEKKO_NEO_ORIGINAL") == "1":
        return model
    companion = model.parent / ".companions"
    selector = companion / "NeoHorse-active.txt"
    if not selector.is_file():
        return model
    selected = selector.read_text(encoding="utf-8-sig").strip()
    allowed = ("EO", "Fit", "Fast", "Hybrid", "Sprint")
    if selected not in {f"NeoHorse-{variant}.gguf" for variant in allowed}:
        raise ValueError("Invalid NeoHorse-active.txt, remove it to use the original")
    candidate = companion / selected
    if not candidate.is_file() or candidate.resolve().parent != companion.resolve():
        raise FileNotFoundError(candidate)
    return candidate


def fast_profile(weights):
    return (weights.name == "NeoHorse-Fast.gguf" and os.getenv("NEKKO_NEO_PROFILE") != "baseline"
            and os.getenv("NEKKO_DISABLE_FAST_TUNING") != "1")


def command(model, name, port, context, draft, kv, weights=None):
    neo = model.name.casefold() == NEO.casefold()
    if weights is None:
        weights = neo_weights(model) if neo else model
    tuned = neo and fast_profile(weights)
    mini = model.name.lower() == MINI.lower()
    if mini and draft == "mtp":
        draft = "none"
    if mini:
        # The 0.12.1025 daemon requests turbo3 for every loop. T2 alone fits
        # 128K on Polaris with turbo4. Keep DSpark within its tested budget.
        if draft == "t2":
            kv = "turbo4"
        elif draft != "none" or kv != "turbo4":
            kv = "turbo3"
    elif neo:
        # Existing desktop daemons cap non-Mini models at 8192/q8.
        context, kv = 131072, "turbo4"
    else:
        kv, draft = "q8_0", "none"
    limit = 131072 if kv in ("turbo3", "turbo4") else 8192
    fast = sparse_moe(model, draft, kv)
    batch = "1024" if fast and os.environ.get("NEKKO_SMALL_BATCH") != "1" else "512"
    ubatch = batch if fast else "128"
    if neo:
        # 1024-row microbatches regress at high KV occupancy on the 8 GiB card.
        batch, ubatch = "1024", "512"
    args = [ROOT / "bin/llama-server.exe", "--no-webui", "--jinja", "-m", weights,
            "-a", name, "--host", "127.0.0.1", "--port", str(port), "-ngl", "99",
            "-t", "4" if tuned else "12", "-b", batch, "-ub", ubatch, "--device", "Vulkan0", "-kvu",
            "-fa", "on", "-np", "1", "-c", str(min(limit, context)), "-ctk", kv, "-ctv", kv]
    # Explicit for older engines too. The Windows reader falls back on unsupported volumes.
    if os.getenv("NEKKO_DISABLE_DIRECT_IO") != "1":
        args += ["--load-mode", "dio"]
    if neo:
        if not tuned and os.getenv("NEKKO_DISABLE_BACKEND_SAMPLING") != "1" and os.getenv("NEKKO_NEO_PROFILE") != "baseline":
            args.append("--backend-sampling")
        projector = model.with_name("Qwen3.5-9B.mmproj-Q8_0.gguf")
        if not projector.is_file():
            raise FileNotFoundError(projector)
        args += ["--fit", "off", "--mmproj", projector, "--no-mmproj-offload",
                 "--cache-ram", "0",
                 "--temp", "0.7", "--top-p", "0.8", "--top-k", "20",
                 "--min-p", "0", "--presence-penalty", "1.5", "--repeat-penalty", "1.0"]
    if mini:
        # OpenBMB's general non-thinking preset. Thinking requests override it.
        args += ["--fit", "off", "--reasoning", "auto", "--temp", "0.7",
                 "--top-p", "0.80", "--top-k", "20", "--min-p", "0",
                 "--presence-penalty", "1.5", "--repeat-penalty", "1.0"]
        if draft in ("dspark", "t2-dspark"):
            head = model.parent / "MiniCPM5-Polaris" / DSPARK
            if not head.is_file():
                raise FileNotFoundError(head)
            args += ["--model-draft", head, "--spec-type", "draft-dspark",
                     "-ctkd", "turbo3", "-ctvd", "turbo3",
                     "--spec-draft-n-max", "4", "--spec-draft-p-min", "0"]
    return args


def contain_children():
    # The daemon may terminate Python directly when switching to diffusion.
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = ctypes.c_void_p
    job = ctypes.c_void_p(kernel.CreateJobObjectW(None, None))
    info = (ctypes.c_uint32 * 36)()
    info[4] = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not job or not kernel.SetInformationJobObject(job, 9, info, ctypes.sizeof(info)) or not kernel.AssignProcessToJobObject(job, ctypes.c_void_p(-1)):
        raise ctypes.WinError(ctypes.get_last_error())


def configure_moe(model, draft, kv):
    for flag in ("GGML_VK_POLARIS_MOE", "GGML_VK_POLARIS_MOE4"):
        os.environ.pop(flag, None)
    if sparse_moe(model, draft, kv):
        os.environ["GGML_VK_POLARIS_MOE"] = "1"
        if os.environ.get("NEKKO_DISABLE_MOE4") != "1":
            os.environ["GGML_VK_POLARIS_MOE4"] = "1"


def configure_neo(model, weights=None):
    for key in ("GGML_VK_VALIGHT", "NEKKO_GDN", "GGML_VK_VALIGHT_GDN_LANES",
                "NEKKO_T4_PREFILL", "NEKKO_T4_DECODE", "NEKKO_IQ3S", "LLAMA_KV_ROWS_DISABLE",
                "NEKKO_CHECKPOINT_TAIL", "POL_TILE",
                "POL_W4", "POL_W6", "POL_MV", "GGML_VK_VALIGHT_MM_MIN"):
        os.environ.pop(key, None)
    if model.name.casefold() == NEO.casefold():
        tuned = fast_profile(weights if weights is not None else neo_weights(model))
        if tuned:
            os.environ.pop("GGML_VK_SINGLE_SYNC", None)
            os.environ.update(GGML_VK_MAX_NODES_PER_SUBMIT="1024", NEKKO_SPARSE_PENALTIES="1")
        os.environ["GGML_VK_IQ3_ROWS"] = "8"
        # Generated epilogues can consume reordered weights with the original layout.
        # Disable them only for this profile, before Vulkan initializes.
        shaders = ROOT / "valight"
        required = ("q4k", "q6k", "repack", "mm_q4k", "mm_q6k")
        if (os.getenv("NEKKO_DISABLE_VALIGHT") != "1"
                and all((shaders / f"valight_{part}.spv").is_file() for part in required)):
            os.environ.update(GGML_VK_VALIGHT=str(shaders), GGML_VK_DISABLE_CODEGEN="1",
                              GGML_VK_VALIGHT_NO_IQ3="1", GGML_VK_VALIGHT_NO_MOE="1",
                              GGML_VK_Q6_ROWS="4", GGML_VK_VALIGHT_NO_INT8="1")
            if os.getenv("NEKKO_DISABLE_WAVE64") != "1":
                # Keep the last two cache snapshots close to long prompt suffixes.
                os.environ.update(POL_TILE="4", NEKKO_CHECKPOINT_TAIL="32", GGML_VK_IQ3_ROWS="4")
                # Only Fast uses four waves for Q4_K. Other weights retain the reference reduction.
                os.environ.update(POL_MV="0", POL_W4="4" if tuned else "8", POL_W6="8", GGML_VK_VALIGHT_MM_MIN="48")
                if os.getenv("NEKKO_NEO_PROFILE") != "baseline":
                    if os.getenv("NEKKO_DISABLE_IQ3S") != "1":
                        os.environ["NEKKO_IQ3S"] = "1"
                    if (shaders / "valight_gdn_prep.spv").is_file() and os.getenv("NEKKO_DISABLE_GDN") != "1":
                        os.environ.update(NEKKO_GDN="1", GGML_VK_VALIGHT_GDN_LANES="8")
                    if os.getenv("NEKKO_DISABLE_T4_PREFILL") != "1":
                        os.environ["NEKKO_T4_PREFILL"] = "1"
                    if (shaders / "neo_t4_decode.spv").is_file() and os.getenv("NEKKO_DISABLE_T4_DECODE") != "1":
                        os.environ["NEKKO_T4_DECODE"] = "1"
                    # One local slot. The indexed layout bypasses both dense T4 paths.
                    if "NEKKO_T4_DECODE" in os.environ or "NEKKO_T4_PREFILL" in os.environ:
                        os.environ["LLAMA_KV_ROWS_DISABLE"] = "1"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--context", type=int, default=8192)
    parser.add_argument("--draft", choices=["mtp", "none", "dspark", "t2", "t2-dspark"], default="none")
    parser.add_argument("--kv", choices=["q8_0", "turbo3", "turbo4"], default="turbo3")
    opts = parser.parse_args()
    if not opts.model.is_absolute() or not opts.model.is_file() or opts.model.suffix.lower() != ".gguf":
        parser.error("Expected absolute local GGUF path")
    contain_children()
    os.environ.pop("LLAMA_MINICPM5_LOOP_ADAPTER", None)
    configure_moe(opts.model, opts.draft, opts.kv)
    loop = loop_path(opts.model, opts.draft)
    if loop:
        os.environ["LLAMA_MINICPM5_LOOP_ADAPTER"] = str(loop)
    os.environ.update(GGML_VK_ALLOW_GRAPHICS_QUEUE="1", GGML_VK_POLARIS_SAFE="1",
                      GGML_VK_SINGLE_SYNC="1", GGML_VK_BATCHED_SUBMITS="1",
                      GGML_VK_MAX_NODES_PER_SUBMIT="512")
    weights = neo_weights(opts.model) if opts.model.name.casefold() == NEO.casefold() else opts.model
    configure_neo(opts.model, weights)
    return subprocess.call(command(**vars(opts), weights=weights), creationflags=subprocess.CREATE_NO_WINDOW)


if __name__ == "__main__":
    raise SystemExit(main())
