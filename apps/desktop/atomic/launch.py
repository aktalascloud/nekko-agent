"""Nekko's supervised loopback endpoint for llama.cpp Vulkan on Polaris."""
import argparse
import ctypes
import hashlib
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
PRECISION = "NeoHorse-Precision.gguf"
FLAT_PRECISION = "NeoHorse_Precision.gguf"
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
    if model.name == FLAT_PRECISION:
        return model
    if os.getenv("NEKKO_NEO_ORIGINAL") == "1":
        return model
    companion = model.parent / ".companions"
    selector = companion / "NeoHorse-active.txt"
    if not selector.is_file():
        precision = companion / PRECISION
        if precision.is_file() and not precision.is_symlink() and model.is_file() and model.samefile(precision):
            return precision
        return model
    selected = selector.read_text(encoding="utf-8-sig").strip()
    allowed = ("EO", "Fit", "Fast", "Precision", "Hybrid", "Sprint")
    if selected not in {f"NeoHorse-{variant}.gguf" for variant in allowed}:
        raise ValueError("Invalid NeoHorse-active.txt, remove it to use the original")
    candidate = companion / selected
    if not candidate.is_file() or candidate.resolve().parent != companion.resolve():
        raise FileNotFoundError(candidate)
    return candidate


def fast_profile(weights):
    return (weights.name in ("NeoHorse-Fast.gguf", PRECISION, FLAT_PRECISION) and os.getenv("NEKKO_NEO_PROFILE") != "baseline"
            and os.getenv("NEKKO_DISABLE_FAST_TUNING") != "1")


def command(model, name, port, context, draft, kv, weights=None):
    neo = model.name.casefold() in (NEO.casefold(), FLAT_PRECISION.casefold())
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


def _adapter_cim_mib():
    """Whole-adapter dedicated usage before loading. No process names leave Windows."""
    if os.name != "nt":
        return None
    try:
        powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        query = ("$ErrorActionPreference='Stop'; "
                 "(Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory "
                 "| Measure-Object -Property DedicatedUsage -Maximum).Maximum")
        raw = subprocess.check_output(
            [powershell, "-NoProfile", "-NonInteractive", "-Command", query],
            timeout=4, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        used = int(raw.strip())
        return (used + 1048575) // 1048576 if used > 0 else None
    except (KeyError, OSError, ValueError, subprocess.SubprocessError):
        return None


def _adapter_pdh_mib():
    """Peak adapter usage across Windows GPUs, without creating a GPU context."""
    if os.name != "nt":
        return None

    class Value(ctypes.Structure):
        _fields_ = [("status", ctypes.c_uint32), ("bytes", ctypes.c_int64)]

    class Row(ctypes.Structure):
        _fields_ = [("name", ctypes.c_wchar_p), ("value", Value)]

    query = ctypes.c_void_p()
    counter = ctypes.c_void_p()
    size, count = ctypes.c_uint32(), ctypes.c_uint32()
    try:
        pdh = ctypes.WinDLL("pdh.dll", winmode=0x800)  # system32 only
        if pdh.PdhOpenQueryW(None, 0, ctypes.byref(query)):
            return None
        try:
            path = r"\GPU Adapter Memory(*)\Dedicated Usage"
            if pdh.PdhAddEnglishCounterW(query, path, 0, ctypes.byref(counter)):
                return None
            if pdh.PdhCollectQueryData(query):
                return None
            args = counter, 0x400, ctypes.byref(size), ctypes.byref(count)  # PDH_FMT_LARGE
            pdh.PdhGetFormattedCounterArrayW(*args, None)
            if not 0 < size.value <= 1024 * 1024:
                return None
            buf = ctypes.create_string_buffer(size.value)
            if pdh.PdhGetFormattedCounterArrayW(*args, buf) or count.value * ctypes.sizeof(Row) > len(buf):
                return None
            rows = (Row * count.value).from_buffer(buf)
            valid = [r.value.bytes for r in rows if r.value.status in (0, 1) and r.value.bytes >= 0]
            return (max(valid) + 1048575) // 1048576 if valid and max(valid) > 0 else None
        finally:
            pdh.PdhCloseQuery(query)
    except (OSError, AttributeError):
        return None


def adapter_usage_mib():
    # CIM is faster on a cold worker here. Use the native PDH counter from
    # FeraVolt #37 when PowerShell is unavailable or its counter has no data.
    return _adapter_cim_mib() or _adapter_pdh_mib()


def precision_plan(used):
    """Select a measured combination, skipping unselected tensors at load time."""
    if used is None or used <= 0:
        return ",", 0
    # RX 580 with 131072 positions. Allow 4892 MiB without expansion
    # or extra weights, 48 MiB for transient allocations and 600 MiB free.
    # One 256-wide K/V head at 131072 positions fits in 256 MiB of FP32.
    available = 8192 - used - 4892 - 48 - 600
    budget = available - 256
    def cap(extra):
        return max(0, min(1024, (available - extra) // 16 * 16))
    if budget < 105:
        return ",", cap(0)
    # Each SSM or attention output is 13.125 MiB, each query or QKV twice that.
    ssm = (17, 13, 14, 12, 16, 10, 6, 8, 9, 4, 20, 1,
           5, 2, 30, 18, 21, 24, 26, 28, 25, 29, 22, 0)
    # The intermediate 32-matrix profile regressed on b13743.
    full = budget >= 735
    extra = 735 if full else 105
    names = [f"blk.{i}.ssm_out.prefill" for i in (ssm if full else ssm[:8])]
    if full:
        names += [f"blk.{i}.{part}.prefill" for i in range(3, 32, 4)
                  for part in ("attn_output", "attn_q")]
        names += [f"blk.{i}.attn_qkv.prefill" for i in (4, 16, 14, 12)]
    return "," + ",".join(names) + ",", cap(extra)


def configure_neo(model, weights=None):
    for key in ("NEKKO_PRECISE_PREFILL", "NEKKO_PREFILL_ALLOW", "GGML_VK_VALIGHT", "NEKKO_GDN", "GGML_VK_VALIGHT_GDN_LANES",
                "NEKKO_T4_PREFILL", "NEKKO_T4_DECODE", "NEKKO_T4_SCRATCH_MIB", "NEKKO_IQ3S", "LLAMA_KV_ROWS_DISABLE",
                "NEKKO_CHECKPOINT_TAIL", "NEKKO_ALIGN_TAIL", "POL_TILE",
                "POL_W4", "POL_W6", "POL_MV", "GGML_VK_VALIGHT_MM_MIN"):
        os.environ.pop(key, None)
    if model.name.casefold() in (NEO.casefold(), FLAT_PRECISION.casefold()):
        weights = weights if weights is not None else neo_weights(model)
        tuned = fast_profile(weights)
        if weights.name in (PRECISION, FLAT_PRECISION):
            enabled = tuned and os.getenv("NEKKO_DISABLE_PRECISE_PREFILL") != "1"
            used = adapter_usage_mib() if tuned else None
            allowed, cap = precision_plan(used)
            if not enabled:
                allowed = ","
            os.environ["NEKKO_PREFILL_ALLOW"] = allowed
            count = allowed.count(".prefill,")
            if tuned:
                os.environ["NEKKO_T4_SCRATCH_MIB"] = str(cap)
            if allowed != ",":
                os.environ["NEKKO_PRECISE_PREFILL"] = "1"
            print(f"NeoHorse prefill Q6_K matrices {count}/48, adapter usage {used} MiB, "
                  f"Turbo4 expansion limit {cap} MiB",
                  file=sys.stderr, flush=True)
        if tuned:
            os.environ.pop("GGML_VK_SINGLE_SYNC", None)
            os.environ.update(GGML_VK_MAX_NODES_PER_SUBMIT="2048", NEKKO_SPARSE_PENALTIES="1")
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
                os.environ.update(POL_TILE="4", NEKKO_CHECKPOINT_TAIL="32",
                                  GGML_VK_IQ3_ROWS="8" if weights.name in (PRECISION, FLAT_PRECISION) and tuned else "4")
                if tuned and weights.name in (PRECISION, FLAT_PRECISION):
                    os.environ.update(POL_TILE="6", NEKKO_ALIGN_TAIL="1")
                # The Fast profiles use four waves for Q4_K. Other weights retain the reference reduction.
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
    weights = neo_weights(opts.model) if opts.model.name.casefold() in (NEO.casefold(), FLAT_PRECISION.casefold()) else opts.model
    configure_neo(opts.model, weights)
    env = dict(os.environ, NEKKO_DISABLE_DIRECT_IO="0")
    return subprocess.call(command(**vars(opts), weights=weights), env=env, creationflags=subprocess.CREATE_NO_WINDOW)


if __name__ == "__main__":
    raise SystemExit(main())
