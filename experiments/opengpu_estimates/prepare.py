"""Select DUT modules from firtool and generate the independent RVV tables."""

from hashlib import sha256
from pathlib import Path

from check import entry

HASHES = {
    "vfrec7": "cd75160a371e0ee0a44c18312b605fbeec2bc1b6b56f3b9bc6851b00dc8a241e",
    "vfrsqrt7": "7f675ca7976026e464152a3d3caf7dfbccb7205f07dcafbc745274e97fb3acbe",
}


def table(name):
    data = Path(name + ".edn").read_bytes()
    if sha256(data).hexdigest() != HASHES[name]:
        raise ValueError(f"Unexpected manual table for {name}")
    values = []
    for line in data.decode().splitlines():
        if not line.startswith("|") or not line[1:].lstrip()[:1].isdigit():
            continue
        fields = list(map(int, line.split("|")[1:]))
        index = fields[0] if name == "vfrec7" else fields[0] * 64 + fields[1]
        if index != len(values) or not 0 <= fields[-1] < 128:
            raise ValueError(line)
        values.append(fields[-1])
    if len(values) != 128:
        raise ValueError(f"Incomplete manual table for {name}")
    if values != [entry(name, i) for i in range(128)]:
        raise ValueError(f"Offline estimates differ from the manual for {name}")
    return values


def prepare():
    with Path("tables.svh").open("w") as out:
        for name in HASHES:
            print(f"function automatic [6:0] {name}(input [6:0] addr);", file=out)
            print("  case (addr)", file=out)
            for i, val in enumerate(table(name)):
                print(f"    7'd{i}: {name} = 7'd{val};", file=out)
            print("  endcase\nendfunction", file=out)
    # firtool also emits assertion/bind layers. Keep the complete synthesizable
    # module and change only its name so both versions can share one testbench.
    for src, dest in (("orig", "Original"), ("fixed", "Repaired")):
        text = Path(src + ".sv").read_text()
        header = "module Fp32EstimateLane("
        if text.count(header) != 1:
            raise ValueError("Unexpected firtool module layout")
        module = text[text.index(header) : text.index("\nendmodule") + len("\nendmodule")]
        Path(dest + ".sv").write_text(module.replace(header, f"module {dest}(") + "\n")


if __name__ == "__main__":
    prepare()
