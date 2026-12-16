"""Local reference-based lead variations, preserving native FX and modulation data."""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from random import Random

from serum_mcp.generation.spec import PresetSpec
from serum_mcp.preset.introspect import extract_spec
from serum_mcp.preset.mapping import apply_spec
from serum_mcp.preset.packer import SerumPreset, pack_file, unpack_file

SOURCES = (
    ("Darren Porter Serum Trance Vol 1", "Leads/Leads 06.SerumPreset", "Classic Anthem"),
    ("Darren Porter Serum Trance Vol 1", "Leads/Leads 02.SerumPreset", "Epic Chords"),
    ("Darren Porter Serum Trance Vol 1", "Leads/Leads 01.SerumPreset", "Resonant Sky"),
    ("Darren Porter Serum Trance Vol 1", "Leads/Leads 07.SerumPreset", "Mystic Horizon"),
    ("Darren Porter Serum 2 Trance Vol 2", "Leads/Trance Lead 1.SerumPreset", "Octave Anthem"),
    ("Darren Porter Serum 2 Trance Vol 2", "Leads/Trance Lead 2.SerumPreset", "Wide Euphoria"),
    ("Darren Porter Serum 2 Trance Vol 2", "Leads/Trance Lead 4.SerumPreset", "Layered Heaven"),
    ("Darren Porter Serum 2 Trance Vol 2", "Leads/Trance Lead 5.SerumPreset", "Infinite Sky"),
    ("Darren Porter Serum Trance Vol 3", "Lead - Big Room .SerumPreset", "Festival Anthem"),
)


def build(root, seed=1984):
    root = Path(root).expanduser().resolve(strict=True)
    packs = root / "Presets" / "Packs"
    tests = root / "Presets" / "Test Banks"
    tests.mkdir(exist_ok=True)
    ids = [int(m.group(1)) for p in tests.iterdir()
           if p.is_dir() and (m := re.match(r"^(\d+)\s*-", p.name))]
    bank = tests / f"{max(ids, default=0)+1:03d} - Signature Euphoric Leads"
    bank.mkdir()
    rng = Random(seed)
    report = []
    for i, (pack, rel, label) in enumerate(SOURCES):
        source = packs / pack / rel
        for j, style in enumerate(("Radiant", "Ascendant")):
            name = f"{i*2+j+1:03d} - {label} {style}"
            try:
                original = unpack_file(source)
                ref = extract_spec(original.data)
                # Change only selected oscillator and amp fields. Do not
                # regenerate FX racks, routing, LFO curves or mod matrix.
                oscs = [o.model_copy(deep=True) for o in ref.oscillators]
                for k, o in enumerate(oscs[:3]):
                    if not o.enabled:
                        continue
                    if o.unison > 1 and o.detune > .001:
                        o.detune = min(1., max(0., o.detune *
                            ((.82 if j == 0 else 1.16) + rng.uniform(-.04,.04))))
                    o.fine = max(-80., min(80., o.fine + (k-1)*(2. if j == 0 else -3.)))
                    if o.volume > .05:
                        o.volume = min(1., o.volume * (1.04 if k == j else .94))
                envs = [ref.envelopes[0].model_copy(deep=True)]
                envs[0].release = min(32., envs[0].release * (1.18 if j else .85))
                spec = PresetSpec(name=name, description="Local signature lead variation",
                                  oscillators=oscs, envelopes=envs)
                data = apply_spec(original.data, spec, only_changes=True)
                meta = dict(original.metadata)
                meta["presetName"] = name
                meta["presetDescription"] = "Local reference-derived variation; original FX retained."
                dest = bank / (name + ".SerumPreset")
                pack_file(SerumPreset(metadata=meta, data=data), dest)
                report.append(dict(name=name, source=str(source), status="written"))
            except Exception as e:
                report.append(dict(name=name, source=str(source), status="failed", error=str(e)))
    print(json.dumps(dict(bank=str(bank), written=sum(r["status"]=="written" for r in report),
                          results=report), indent=2))
    return bank


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", default="/Library/Audio/Presets/Xfer Records/Serum 2 Presets")
    p.add_argument("--seed", type=int, default=1984)
    args = p.parse_args()
    build(args.root, args.seed)


if __name__ == "__main__":
    main()
