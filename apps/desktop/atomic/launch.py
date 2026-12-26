"""Nekko's supervised loopback endpoint for llama.cpp Vulkan on Polaris."""
import argparse
import ctypes
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent
HORSE = "NeoHorse-1-9B-GSQ-RCO-IQ4_XS.gguf"


def command(model, name, port, context, draft, kv):
    horse = model.name.lower() == HORSE.lower()
    aux = model.parent / "NeoHorse-Polaris"
    if not horse:
        kv, draft = "q8_0", "none"
    limit = 131072 if kv == "turbo3" else 8192
    if draft == "mtp":
        limit = min(limit, 65536)
    args = [ROOT / "bin/llama-server.exe", "--no-webui", "--jinja", "-m", model,
            "-a", name, "--host", "127.0.0.1", "--port", str(port), "-ngl", "99",
            "-t", "12", "-b", "512", "-ub", "128", "--device", "Vulkan0", "-kvu",
            "-fa", "on", "-np", "1", "-c", str(min(limit, context)), "-ctk", kv, "-ctv", kv]
    if horse:
        args += ["--fit", "off"]
        projector = aux / "Qwen3.5-9B.mmproj-Q8_0.gguf"
        if projector.is_file():
            args += ["--mmproj", projector, "--no-mmproj-offload"]
        if draft == "mtp":
            head = aux / "NeoHorse-Cyrillic-Q4.gguf"
            if not head.is_file():
                raise FileNotFoundError(head)
            args += ["--model-draft", head, "--spec-type", "draft-mtp",
                     "--spec-draft-n-max", "2", "--spec-draft-p-min", "0.82"]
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--context", type=int, default=8192)
    parser.add_argument("--draft", choices=["mtp", "none"], default="none")
    parser.add_argument("--kv", choices=["q8_0", "turbo3"], default="turbo3")
    opts = parser.parse_args()
    if not opts.model.is_absolute() or not opts.model.is_file() or opts.model.suffix.lower() != ".gguf":
        parser.error("Expected absolute local GGUF path")
    contain_children()
    os.environ.update(GGML_VK_ALLOW_GRAPHICS_QUEUE="1", GGML_VK_POLARIS_SAFE="1",
                      GGML_VK_SINGLE_SYNC="1", GGML_VK_BATCHED_SUBMITS="1",
                      GGML_VK_MAX_NODES_PER_SUBMIT="512")
    return subprocess.call(command(**vars(opts)), creationflags=subprocess.CREATE_NO_WINDOW)


if __name__ == "__main__":
    raise SystemExit(main())
