"""Category-balanced signature expansion, including aggressive Medusa-style leads."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from collections import defaultdict
from pathlib import Path
from random import Random

import cbor2

from serum_mcp.generation.spec import PresetSpec
from serum_mcp.preset.introspect import extract_spec
from serum_mcp.preset.mapping import apply_spec
from serum_mcp.preset.packer import SerumPreset, pack_file, unpack_file

COUNTS = {"Aggressive Leads": 24, "Acids": 20, "Leads": 20,
          "Basses": 12, "Midbasses": 12, "Sequences": 12,
          "Plucks": 10, "Pads": 8, "Keys": 4, "Textures": 3, "Sweeps": 3}
WORDS = ("Voltage", "Obsidian", "Helix", "Rapture", "Nexus", "Eclipse",
         "Vortex", "Ember", "Prism", "Ion", "Aether", "Apex")
TABLES = ("S2 Tables/Analog/AT Perfourmer MKII.wav",
          "S2 Tables/Analog/Saw Octaves Fading.wav",
          "S2 Tables/Analog/MWoog.wav",
          "S2 Tables/Analog/Saw Drift J8.wav",
          "S2 Tables/Analog/SynStringSaw.wav",
          "Analog/PWM Genji.wav")
ALIASES = {"acid":"Acids","bass":"Basses","midbass":"Midbasses",
           "lead":"Leads","pluck":"Plucks","pad":"Pads","key":"Keys",
           "sequence":"Sequences","seqence":"Sequences","texture":"Textures",
           "sweep":"Sweeps"}


def category(path, pack):
    for part in path.relative_to(pack).parts:
        word = re.split(r"[ -]", part.lower())[0].removesuffix(".serumpreset")
        key = word.rstrip("s")
        if key in ALIASES:
            return ALIASES[key]
        if word == "basses":
            return "Basses"
        if word == "midbasses":
            return "Midbasses"
    return None


def clip(v, lo, hi):
    return max(lo, min(hi, v))


def build(root, seed):
    root = Path(root).expanduser().resolve(strict=True)
    os.environ["SERUM_TABLES_PATH"] = str(root/"Tables")
    os.environ["SERUM_SAMPLES_PATH"] = str(root/"Samples")
    groups = defaultdict(list)
    for pack in sorted((root/"Presets"/"Packs").glob("Darren Porter*")):
        for path in sorted(pack.rglob("*")):
            if path.suffix.lower() != ".serumpreset":
                continue
            cat = category(path, pack)
            if not cat:
                continue
            try:
                raw = unpack_file(path)
                spec = extract_spec(raw.data)
                groups[cat].append((path,raw,spec))
                if cat == "Leads" and any(t in path.name.lower()
                                          for t in ("medusa","darudy","big room")):
                    groups["Aggressive Leads"].append((path,raw,spec))
            except Exception as e:
                print("Reference skipped", path.name, e)
    print("Reference categories:", {k:len(v) for k,v in groups.items()})
    if not any("medusa" in p.name.lower() for p,_,_ in groups["Aggressive Leads"]):
        raise RuntimeError("Medusa reference was not located")
    tables = [t for t in TABLES if (root/"Tables"/t).is_file()]
    tests = root/"Presets"/"Test Banks"
    tests.mkdir(exist_ok=True)
    ids = [int(m[1]) for p in tests.iterdir()
           if p.is_dir() and (m:=re.match(r"^(\d+)\s*-",p.name))]
    bank = tests/f"{max(ids,default=0)+1:03d} - Trance Arsenal 128"
    bank.mkdir()
    rng = Random(seed)
    seen, report = set(), []
    number = 0
    for cat,count in COUNTS.items():
        folder = bank/f"{list(COUNTS).index(cat)+1:02d} - {cat}"
        folder.mkdir()
        refs = groups[cat]
        for i in range(count):
            number += 1
            name = f"{number:03d} - {WORDS[i%12]} {cat} {i//12+1}"
            errors = []
            for attempt in range(min(len(refs),8)):
                path,raw,ref = refs[(i+attempt)%len(refs)]
                try:
                    oscs = [o.model_copy(deep=True) for o in ref.oscillators]
                    envs = [e.model_copy(deep=True) for e in ref.envelopes]
                    filters = [f.model_copy(deep=True) for f in ref.filters]
                    active = [k for k,o in enumerate(oscs[:3]) if o.enabled]
                    for k in active:
                        o = oscs[k]
                        if o.unison>1:
                            o.detune = clip(o.detune*rng.uniform(.72,1.3),0.,.65)
                        o.fine = clip(o.fine+rng.choice((-4.,-2.,2.,4.)), -80.,80.)
                        if o.volume>.05:
                            o.volume = clip(o.volume*rng.uniform(.8,1.1),.01,1.)
                    if cat=="Aggressive Leads" and active:
                        # Preserve the native serial filters and all FX buses.
                        # Change phase-distortion amount, table position, and
                        # pitch relationships instead of stacking supersaws.
                        k = active[i%len(active)]
                        o = oscs[k]
                        if o.warp_mode=="kPD_OSC":
                            o.warp_amount=clip(o.warp_amount+(-.10,.12,.23,.34)[i%4],.03,.75)
                        o.table_position=clip(o.table_position+(-40.,22.,55.,-18.)[i%4],0.,256.)
                        if tables and i%3==1 and not any(
                            getattr(o,a,None) for a in ("sample_playback_source",
                            "granular_source","spectral_source","multisample_source","sample_source")):
                            o.wavetable=tables[i%len(tables)]
                        if len(active)>1 and i%4==2:
                            o.octave=clip(o.octave+1,-4,4)
                        for f in filters:
                            if f.enabled and f.type=="DirtyMg":
                                f.drive=clip(f.drive*(.65,.82,1.,.92)[i%4],0.,100.)
                                f.resonance=clip(f.resonance+(-16.,8.,-6.,12.)[i%4],0.,80.)
                                f.var=clip(f.var+(-20.,15.,5.,-8.)[i%4],0.,100.)
                    elif active and cat not in ("Basses","Midbasses","Sweeps"):
                        k=active[i%len(active)]
                        o=oscs[k]
                        o.table_position=clip(o.table_position+rng.choice((-25.,18.,38.)),0.,256.)
                    if envs:
                        envs[0].release=clip(envs[0].release*rng.uniform(.65,1.45),0.,32.)
                    # Vary modulation envelope timing, keeping the actual
                    # reference modulation matrix and LFO shapes intact.
                    if len(envs)>1:
                        envs[1].decay=clip(envs[1].decay*(.55,.8,1.25,1.6)[i%4],0.,32.)
                    spec=PresetSpec(name=name,description="Local signature variation",
                                    oscillators=oscs,envelopes=envs,filters=filters)
                    data=apply_spec(raw.data,spec,only_changes=True)
                    # Native FX are preserved verbatim: especially Medusa's
                    # parallel buses, level trims and unmodeled parameters.
                    if data==raw.data:
                        raise ValueError("Unchanged state")
                    digest=hashlib.sha256(cbor2.dumps(data,canonical=True)).hexdigest()
                    if digest in seen:
                        raise ValueError("Duplicate state")
                    meta=dict(raw.metadata)
                    meta.update(presetName=name,presetDescription="Signature-derived test variation")
                    pack_file(SerumPreset(metadata=meta,data=data),folder/(name+".SerumPreset"))
                    seen.add(digest)
                    report.append(dict(name=name,category=cat,source=str(path),status="written"))
                    break
                except Exception as exc:
                    errors.append(str(exc))
            else:
                report.append(dict(name=name,category=cat,status="failed",errors=errors))
    out=Path.home()/"Documents"/"SynthLab"/"Reports"
    out.mkdir(parents=True,exist_ok=True)
    (out/(bank.name+".json")).write_text(json.dumps(report,indent=2))
    print("Written",len(seen),"of",sum(COUNTS.values()),"to",bank)
    for row in report:
        if row["status"]!="written":
            print(row)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",default="/Library/Audio/Presets/Xfer Records/Serum 2 Presets")
    p.add_argument("--seed",type=int,default=2718)
    a=p.parse_args()
    build(a.root,a.seed)


if __name__=="__main__":
    main()
