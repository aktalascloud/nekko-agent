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

def replay(repo, base, patches, excludes=(), expected_tree=None):
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index"))
        git(repo, "read-tree", base, env=env)
        for p in patches:
            git(repo, "apply", "--cached", "--whitespace=nowarn", str(p), env=env)
        if expected_tree:
            if git(repo, "write-tree", env=env).decode().strip() != expected_tree:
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
replay(ROOT, BASE, [PATCHES / p for p in series], [exclude])
llama = Path(os.environ.get("NEKKO_LLAMA_SOURCE", ROOT / "vendor/llama.cpp"))
if (llama / ".git").exists() or os.environ.get("NEKKO_LLAMA_SOURCE"):
    directory = PATCHES / "llama.cpp"
    ordered = (directory / "series").read_text(encoding="utf8").splitlines()
    replay(llama, (directory / "base-commit").read_text().strip(), [directory / name for name in ordered],
           expected_tree="d4c44cd4641443a98898aaf6968b729d759b2684")
    print("llama.cpp Polaris replay OK")
engine = Path(os.environ.get("NEKKO_ATOMIC_SOURCE", ROOT / "vendor/atomic-engine"))
atomic = sorted((PATCHES / "atomic-engine").glob("*.patch"))
emit("atomic-engine/series", "".join(p.name + "\n" for p in atomic).encode())
if (engine / ".git").exists():
    replay(engine, (PATCHES / "atomic-engine/base-commit").read_text().strip(), atomic,
           expected_tree="6111bee64a326a0b2655d14ce5426c4673f82873")
    print("Atomic Engine replay OK")
sd = ROOT / "vendor/stable-diffusion.cpp"
diffusion = sorted((PATCHES / "stable-diffusion.cpp").glob("*.patch"))
emit("stable-diffusion.cpp/series", "".join(p.name + "\n" for p in diffusion).encode())
if (sd / ".git").exists():
    replay(sd, (PATCHES / "stable-diffusion.cpp/base-commit").read_text().strip(), diffusion,
           expected_tree="3eb547cccfc8fc95c1c0fde4169951b6d3521204")
    print("stable-diffusion.cpp replay OK")
print("Nekko replay OK")
