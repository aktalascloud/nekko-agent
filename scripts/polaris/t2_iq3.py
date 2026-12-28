"""Derive experimental T2 variants from the pinned Apache-2.0 SPSA v1 adapter."""
import argparse
import hashlib
import struct
from pathlib import Path

SOURCE = "minicpm5_loop_12_18_t2_spsa_v1.loopbin"
SHA256 = "534e2ef4eb1420eb578edd731b1abbccae18973db129e3600e4c9bcb7a85136f"
# Multipliers for entry gates and pass-two router corrections.
GAINS = {
    "entry": (1., 0.), "router": (0., 1.), "half": (.5, .5),
    "quarter": (.25, .25), "eighth": (.125, .125), "zero": (0., 0.),
}


def derive(source, profile):
    if len(source) != 430656 or hashlib.sha256(source).hexdigest() != SHA256:
        raise ValueError("Expected the original MiniCPM5 [12,18) SPSA v1 adapter")
    entry, router = GAINS[profile]
    output = bytearray(source)
    # Header is 832 bytes. Scale ws.gs + ws.gm, then router.bias_delta.
    # The norms, low-rank projections and LoopCD coefficient stay intact.
    for start, end, factor in ((8192, 24576, entry), (425984, 429824, router)):
        for offset in range(832 + start, 832 + end, 4):
            value, = struct.unpack_from("<f", source, offset)
            struct.pack_into("<f", output, offset, value * factor)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="MiniCPM5-Polaris folder containing SPSA v1")
    parser.add_argument("profile", choices=GAINS)
    parser.add_argument("--output", type=Path, help="new directory for test variants")
    args = parser.parse_args()
    data = derive((args.directory / SOURCE).read_bytes(), args.profile)
    folder = args.output or args.directory
    folder.mkdir(exist_ok=True, parents=True)
    path = folder / f"minicpm5_t2_iq3_{args.profile}.loopbin"
    if not path.exists():
        with path.open("xb") as file:
            file.write(data)
    if path.read_bytes() != data:
        raise SystemExit(f"Refusing to overwrite a different adapter at {path}")
    print(hashlib.sha256(data).hexdigest(), path)
