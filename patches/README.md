# Nekko Polaris · patch map

See [Polaris build instructions](../scripts/polaris/README.md) for the Windows Vulkan release.

| Project | Upstream base | Ordered changes | Scope |
|---|---|---|---|
| Nekko | [b48f588d1](https://github.com/nekko-labs/nekko-agent/commit/b48f588d1b7830e7b1ff23b7fb6dbe91941eb57f) | [four topics](series) | Russian UI, runtimes, swarm and RSI, Windows build and docs |
| llama.cpp | [7635c1fd4](https://github.com/ggml-org/llama.cpp/commit/7635c1fd4ea1183536bbefe7bf1f2d5aafafdad9) | [Polaris](llama.cpp/series) | Haswell, Vulkan, TurboQuant, MiniCPM5 T2, NeoHorse · Valight Q4_K/Q6_K, GDN, IQ3_S, Turbo4 GQA, Windows DIO for weights and mtmd, bounded top-k, optional mixed-precision prefill, head-wise FP32 Turbo4 staging |
| Atomic Engine | [7927c244c](https://github.com/AtomicBot-ai/atomic-engine/commit/7927c244c094e8220600f78cf256d6c2123bd852) | [fourteen patches](atomic-engine/series) | Windows HIP, Muse Glimmer 1.5 on RDNA2, Qwen4, MTP, HybridSpec, IQ3_S, TurboQuant experiments, ThinLTO and streaming |
| stable-diffusion.cpp | [400a53052](https://github.com/leejet/stable-diffusion.cpp/commit/400a53052b71177602590abfb33f8a39829d7d0a) | [two patches](stable-diffusion.cpp/series) | MOSS Cache-DiT and [large embedded images](https://github.com/leejet/stable-diffusion.cpp/pull/2576) |

## Historical FeraVolt HIP build 0.12.1024

Check out the release tag. See the [build environment](../docs/feravolt.md) for prerequisites. The Windows build initialises missing checkouts under `vendor/`, checks the expected Git trees, and archives each runtime and its patched source separately.

```powershell
pwsh -File scripts/build-gfx1031.ps1 -Tools $env:NEKKO_BUILD_TOOLS -Version 0.12.1024 -Pinned
python -B patches/export.py --check
```

## Move to a new base

1. Fetch and review all three upstream branches and relevant open pull requests. Use a fresh worktree to merge the new application base. Resolve conflicts in source files first.
2. For each engine, use a clean checkout at its new base and apply the patches in `series` order. Drop changes already upstream. Retest and export any revised engine patches with `git format-patch`. Update its `base-commit`, the expected commit and tree in [build-gfx1031.ps1](../scripts/build-gfx1031.ps1), and the archive revision in [archive-gfx1031.py](../scripts/archive-gfx1031.py).
3. Update [base-commit](base-commit) and commit the application changes. Run `python -B patches/export.py --write`. Export reads committed content. Review and commit the refreshed diffs and series. Run `python -B patches/export.py --check` with both engine checkouts present. Expect three successful replay messages. Replay uses temporary Git indexes.
4. Run the application, hardware and model checks in the [guide](../docs/feravolt.md). An ordinary build refreshes the Kilo roster. Pin only when reproducing a known release. Verify hashes of the uploaded assets against the staged files.

A clean replay proves the source trees match. Each new base still needs runtime tests. The [release channel](https://github.com/aktalascloud/nekko-agent/releases) belongs to FeraVolt.

The local Vulkan patch adapts narrow MoE tiles from [llama.cpp #35757](https://github.com/ggml-org/llama.cpp/pull/35757)
and initialization of tile selection from [#35902](https://github.com/ggml-org/llama.cpp/pull/35902).
Only the relevant changes are included. Set NEKKO_DISABLE_POLARIS_MOE=1 before startup to revert to 128-token microbatches and standard tiles.

[03-moe4-gcn](llama.cpp/03-moe4-gcn.patch) adapts [llama.cpp PR 35952](https://github.com/ggml-org/llama.cpp/pull/35952)
at b3162c12bf48bbb7c72fa025acbbd9bee5d1823a. The four-row gate/up and down/sum kernels require
GGML_VK_POLARIS_MOE4 and the existing Polaris Wave64 device check. The desktop opts in for
MiniCPM5 Turbo4 without a draft or loop. Set NEKKO_DISABLE_MOE4=1 to revert only this change.
NEKKO_SMALL_BATCH=1 restores 512-token batches. NEKKO_DISABLE_POLARIS_MOE=1 disables both MoE changes.
