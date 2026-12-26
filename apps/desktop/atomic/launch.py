"""Nekko's supervised loopback endpoint for llama.cpp Vulkan on Polaris."""
import argparse
import ctypes
import hashlib
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent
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


def command(model, name, port, context, draft, kv):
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
    else:
        kv, draft = "q8_0", "none"
    limit = 131072 if kv in ("turbo3", "turbo4") else 8192
    fast = sparse_moe(model, draft, kv)
    batch = "1024" if fast and os.environ.get("NEKKO_SMALL_BATCH") != "1" else "512"
    ubatch = batch if fast else "128"
    args = [ROOT / "bin/llama-server.exe", "--no-webui", "--jinja", "-m", model,
            "-a", name, "--host", "127.0.0.1", "--port", str(port), "-ngl", "99",
            "-t", "12", "-b", batch, "-ub", ubatch, "--device", "Vulkan0", "-kvu",
            "-fa", "on", "-np", "1", "-c", str(min(limit, context)), "-ctk", kv, "-ctv", kv]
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
    return subprocess.call(command(**vars(opts)), creationflags=subprocess.CREATE_NO_WINDOW)


if __name__ == "__main__":
    raise SystemExit(main())
