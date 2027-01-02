"""Generate and replay topic diffs in a temporary index without touching the checkout."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PATCHES = ROOT / "patches"
BASE = (PATCHES / "base-commit").read_text().strip()
parser = argparse.ArgumentParser()
action = parser.add_mutually_exclusive_group(required=True)
action.add_argument("--write", action="store_true")
action.add_argument("--check", action="store_true")
opts = parser.parse_args()

def git(repo, *args, env=None):
    return subprocess.check_output(["git", "-C", str(repo), "-c", "core.autocrlf=false", *args], env=env)

def emit(name, expected):
    path = PATCHES / name
    if opts.write:
        path.write_bytes(expected)
    elif path.read_bytes() != expected:
        raise SystemExit(f"Regenerate {name} from committed changes")

def ordered_patches(directory):
    names = (directory / "series").read_text(encoding="utf8").splitlines()
    if sorted(names) != sorted(p.name for p in directory.glob("*.patch")):
        raise SystemExit(f"Check missing, duplicate or unlisted patches in {directory}")
    return [directory / name for name in names]

def replay(repo, base, patches, excludes=(), expected_tree=None):
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index"))
        git(repo, "read-tree", base, env=env)
        for p in patches:
            git(repo, "apply", "--cached", "--whitespace=nowarn", str(p), env=env)
        if expected_tree:
            # A partial clone may omit large unchanged fixtures. Their object
            # IDs still participate in the exact tree comparison below.
            flags = ("--missing-ok",) if b".promisor=true" in git(repo, "config", "--local", "--list") else ()
            if git(repo, "write-tree", *flags, env=env).decode().strip() != expected_tree:
                raise SystemExit(f"Unexpected replay tree for {repo}")
            return
        git(repo, "diff", "--exit-code", "--cached", "HEAD", "--", ".", *excludes, env=env)

def group(p):
    if any(s in p for s in ("russian", "ru.json", "ruEngine.json", "i18n.", "locale.ts", "texts.ts", "texts.test.ts", "onboardingMessages",
                            "firstPromptIntroGate", "CleanStartGreeting", "ChatMetrics.", "ComposerEffortPicker.test", "LanguagePicker", "WorkspaceCard.tsx", "agentPanelView.ts", "ModePanel.tsx", "electron.vite.")):
        return "0001-russian.patch"
    if any(s in p for s in ("/atomic/", "atomicPeers", "AtomicPanel", "RsiMemory", "ChatPane.tsx", "turns.rs", "openai_compat", "preload/", "windowChrome", "global.d.ts", "main/index.ts", "shared/src/chat")) and not p.endswith("launch.py"):
        return "0003-swarm-rsi-kilo.patch"
    if p.startswith(("docs/", "scripts/", "AGENTS", ".git", "spec/")):
        return "0004-build-and-docs.patch"
    return "0002-local-runtimes.patch"

topics = {}
exclude = ":(exclude)patches/**"
for path in git(ROOT, "diff", "--name-only", "-z", "--no-renames", BASE, "HEAD", "--", ".", exclude).decode().split("\0"):
    if path:
        topics.setdefault(group(path), []).append(path)
for name, files in sorted(topics.items()):
    emit(name, git(ROOT, "diff", "--no-renames", "--no-ext-diff", "--no-textconv", "--full-index", "--binary",
                   "--no-color", "--diff-algorithm=myers", BASE, "HEAD", "--", *files))
series = sorted(topics)
emit("series", "".join(n + "\n" for n in series).encode())
replay(ROOT, BASE, ordered_patches(PATCHES), [exclude])
llama = Path(os.environ.get("NEKKO_LLAMA_SOURCE", ROOT / "vendor/llama.cpp"))
directory = PATCHES / "llama.cpp"
ordered = ordered_patches(directory)
if (llama / ".git").exists() or os.environ.get("NEKKO_LLAMA_SOURCE"):
    replay(llama, (directory / "base-commit").read_text().strip(), ordered,
           expected_tree="c939fb3d792e36f6a04f65ea5ad6b14997e292bb")
    print("llama.cpp Polaris replay OK")
else:
    print("llama.cpp skipped (set NEKKO_LLAMA_SOURCE)")
sd = Path(os.environ.get("NEKKO_SD_SOURCE", ROOT / "vendor/stable-diffusion.cpp"))
diffusion = sorted((PATCHES / "stable-diffusion.cpp").glob("*.patch"))
emit("stable-diffusion.cpp/series", "".join(p.name + "\n" for p in diffusion).encode())
if (sd / ".git").exists() or os.environ.get("NEKKO_SD_SOURCE"):
    replay(sd, (PATCHES / "stable-diffusion.cpp/base-commit").read_text().strip(), diffusion,
           expected_tree="17af63c4031e3ef651a1e2efb5544c3eb57e69ee")
    print("stable-diffusion.cpp replay OK")
else:
    print("stable-diffusion.cpp skipped (set NEKKO_SD_SOURCE)")
tiny = Path(os.environ.get("NEKKO_TINYASR_SOURCE", ROOT / "vendor/tinyasr"))
directory = PATCHES / "tinyasr"
ordered = ordered_patches(directory)
if (tiny / ".git").exists() or os.environ.get("NEKKO_TINYASR_SOURCE"):
    replay(tiny, (directory / "base-commit").read_text().strip(), ordered,
           expected_tree="ea05a1872cafe511eb4bc98c9d1901316b784f43")
    print("TinyASR replay OK")
else:
    print("TinyASR skipped (set NEKKO_TINYASR_SOURCE)")
print("Nekko replay OK")
