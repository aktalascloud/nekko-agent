"""Export just the GGUF KV section from the original Muse Glimmer checkpoint.

No model tensor or existing GGUF is read. A GGUF packer appends this blob
after the magic, version and tensor count, before tensor descriptors.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
from struct import pack
import sys
import tempfile

SOURCE = Path("C:/AI/MODELS/sources/Muse-Glimmer-1.5-30B-OpenUncensored-BF16")
ARCH = "muse-glimmer"
REVISION = "efcdce88c6f18667ce7e03fc3b03a910c06586ef"
U32, I32, F32, BOOL, STRING, ARRAY = 4, 5, 6, 7, 8, 9
O200K = (
    r"[^\r\n\p{L}\p{N}]?[\p{Lu}\p{Lt}\p{Lm}\p{Lo}\p{M}]*[\p{Ll}\p{Lm}\p{Lo}\p{M}]+(?i:'s|'t|'re|'ve|'m|'ll|'d)?"
    r"|[^\r\n\p{L}\p{N}]?[\p{Lu}\p{Lt}\p{Lm}\p{Lo}\p{M}]+[\p{Ll}\p{Lm}\p{Lo}\p{M}]*(?i:'s|'t|'re|'ve|'m|'ll|'d)?"
    r"|\p{N}{1,3}| ?[^\s\p{L}\p{N}]+[\r\n/]*|\s*[\r\n]+|\s+(?!\S)|\s+"
)


def require(test, name):
    if not test:
        raise ValueError(name)


def string(value):
    raw = value.encode("utf-8")
    return pack("<Q", len(raw)) + raw


def serialize(kind, value):
    if kind == STRING:
        return string(value)
    if kind == ARRAY:
        subtype, items = value
        head = pack("<IQ", subtype, len(items))
        if subtype == STRING:
            return head + b"".join(map(string, items))
        code = {I32: "i", BOOL: "?"}[subtype]
        return head + pack(f"<{len(items)}{code}", *items)
    return pack({U32: "<I", BOOL: "<?", F32: "<f"}[kind], value)


def export(source, file_type, name):
    def load(filename):
        return json.loads((source / filename).read_bytes())
    config = load("config.json")
    cfg = config["text_config"]
    generation = load("generation_config.json")
    tokenizer = load("tokenizer.json")
    tok_cfg = load("tokenizer_config.json")
    template = (source / "chat_template.jinja").read_bytes().decode("utf-8")
    model = tokenizer["model"]
    require(cfg["model_type"] == "muse_glimmer_text", "text architecture")
    require(cfg["hidden_activation"] == "silu" and not cfg["attention_bias"], "dense model")
    n = cfg["num_hidden_layers"]
    sw = [x == "sliding_attention" for x in cfg["layer_types"]]
    theta = cfg["rope_parameters"]["rope_theta"]
    require(n == len(sw) and set(cfg["layer_types"]) == {"sliding_attention", "full_attention"}, "SWA")
    require(cfg["layer_rope_theta"] == [theta if window else 0 for window in sw], "RoPE")
    require(model["type"] == "BPE" and tokenizer["normalizer"] is None, "expected raw BPE")
    split, byte = tokenizer["pre_tokenizer"]["pretokenizers"]
    require(split["pattern"]["Regex"] == O200K and split["behavior"] == "Isolated"
            and not split["invert"], "pretokenization")
    require(byte["type"] == "ByteLevel" and not byte["add_prefix_space"] and not byte["use_regex"], "byte BPE")
    tokens = [None] * cfg["vocab_size"]
    kinds = [1] * len(tokens)
    for value, index in model["vocab"].items():
        require(0 <= index < len(tokens) and tokens[index] is None, "BPE id collision")
        tokens[index] = value
    specials = {}
    for item in tokenizer["added_tokens"]:
        index, value = item["id"], item["content"]
        require(item["special"] and not any(item[k] for k in ("lstrip", "rstrip", "normalized", "single_word")), "special flags")
        require(0 <= index < len(tokens) and tokens[index] is None, "special id collision")
        tokens[index], kinds[index] = value, 3
        specials[value] = index
    require(set(tok_cfg["extra_special_tokens"]) == set(specials), "special list")
    require(None not in tokens and len(set(tokens)) == len(tokens), "incomplete vocabulary")
    require(specials[tok_cfg["bos_token"]] == cfg["bos_token_id"] == generation["bos_token_id"], "BOS")
    require(specials[tok_cfg["pad_token"]] == cfg["pad_token_id"] == generation["pad_token_id"], "PAD")
    require(specials[tok_cfg["eos_token"]] == cfg["eos_token_id"], "EOS")
    require(generation["eos_token_id"] == [cfg["eos_token_id"], specials["<|eot|>"]], "end ids")
    merges = []
    for left, right in model["merges"]:
        require(left in model["vocab"] and right in model["vocab"] and left + right in model["vocab"], "bad merge")
        merges.append(left + " " + right)
    entries = {
        "general.architecture": (STRING, ARCH),
        "general.type": (STRING, "model"),
        "general.name": (STRING, name),
        "general.source.url": (STRING, "https://huggingface.co/OpenUncensored/Muse-Glimmer-1.5-30B-Uncensored/tree/" + REVISION),
        "general.license": (STRING, "apache-2.0"),
        "general.file_type": (U32, file_type),
        "general.quantization_version": (U32, 2),
        "general.alignment": (U32, 32),
    }
    for dest, src in {
        "block_count": "num_hidden_layers",
        "context_length": "max_position_embeddings",
        "embedding_length": "hidden_size",
        "feed_forward_length": "intermediate_size",
        "attention.head_count": "num_attention_heads",
        "attention.head_count_kv": "num_key_value_heads",
        "attention.key_length": "head_dim",
        "attention.value_length": "head_dim",
        "attention.sliding_window": "sliding_window",
        "rope.dimension_count": "head_dim",
        "vocab_size": "vocab_size",
    }.items():
        entries[ARCH + "." + dest] = (U32, cfg[src])
    entries.update({
        ARCH + ".attention.sliding_window_pattern": (ARRAY, (BOOL, sw)),
        ARCH + ".attention.layer_norm_rms_epsilon": (F32, cfg["rms_norm_eps"]),
        ARCH + ".attention.post_norm_eps": (F32, cfg["post_norm_eps"]),
        ARCH + ".rope.freq_base": (F32, theta),
        ARCH + ".final_logit_softcapping": (F32, cfg["final_logit_softcapping"]),
        ARCH + ".logit_scale": (F32, cfg["output_multiplier"]),
        "tokenizer.ggml.model": (STRING, "gpt2"),
        "tokenizer.ggml.pre": (STRING, "o200k" if model["ignore_merges"] else "llama4"),
        "tokenizer.ggml.tokens": (ARRAY, (STRING, tokens)),
        "tokenizer.ggml.token_type": (ARRAY, (I32, kinds)),
        "tokenizer.ggml.merges": (ARRAY, (STRING, merges)),
        "tokenizer.ggml.bos_token_id": (U32, cfg["bos_token_id"]),
        "tokenizer.ggml.eos_token_id": (U32, cfg["eos_token_id"]),
        "tokenizer.ggml.eot_token_id": (U32, specials["<|eot|>"]),
        "tokenizer.ggml.eom_token_id": (U32, specials["<|eom|>"]),
        "tokenizer.ggml.padding_token_id": (U32, cfg["pad_token_id"]),
        "tokenizer.ggml.add_bos_token": (BOOL, tokenizer["post_processor"]["single"][0]["SpecialToken"]["id"] == tok_cfg["bos_token"]),
        "tokenizer.ggml.add_eos_token": (BOOL, False),
        "tokenizer.chat_template": (STRING, template),
    })
    raw = b"".join(string(k) + pack("<I", kind) + serialize(kind, v)
                   for k, (kind, v) in entries.items())
    return pack("<Q", len(entries)) + raw


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--source", type=Path, default=SOURCE)
    p.add_argument("--output", type=Path, default=Path(__file__).with_name("bf16-meta.bin"))
    p.add_argument("--file-type", type=int, default=28)
    p.add_argument("--name", default="Muse Glimmer 1.5 30B OpenUncensored IQ2_S")
    args = p.parse_args()
    raw = export(args.source, args.file_type, args.name)
    with tempfile.NamedTemporaryFile(dir=args.output.parent, delete=False) as tmp:
        tmp.write(raw)
    try:
        os.replace(tmp.name, args.output)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    print(len(raw), hashlib.sha256(raw).hexdigest())


if __name__ == "__main__":
    main()
