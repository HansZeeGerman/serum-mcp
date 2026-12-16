"""128 distinct reference-derived trance leads, locally installed and numbered."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from random import Random

from serum_mcp.generation.spec import PresetSpec
from serum_mcp.preset.introspect import extract_spec
from serum_mcp.preset.mapping import apply_spec
from serum_mcp.preset.packer import SerumPreset, pack_file, unpack_file
from serum_mcp.preset.schema import SIMPLE_WAVETABLES

# Each family has its own pitch, articulation, spectrum and FX intent.
FAMILIES = (
    ("Anthem", 1.05, .76, .18, .95, .95),
    ("Vintage", .78, .85, .22, .75, .85),
    ("Laser", .65, .48, .09, .65, .65),
    ("Cathedral", 1.15, .92, .48, 1.15, 1.30),
    ("Octave", .95, .80, .16, .85, .95),
    ("Silk", .85, .92, .30, 1.05, 1.15),
    ("Pulse", .75, .30, .12, 1.10, .80),
    ("Festival", 1.25, .85, .22, .85, .90),
    ("Resonant", .90, .62, .14, 1.15, .85),
    ("Dream", 1.05, .90, .45, 1.20, 1.25),
    ("Glass", .70, .56, .20, 1.20, 1.05),
    ("Unity", .60, .80, .18, .85, .90),
    ("Afterglow", .95, .70, .40, 1.25, 1.20),
    ("Tech", .72, .48, .10, .65, .65),
    ("Sunrise", 1.12, .88, .26, 1.10, 1.15),
    ("Finale", 1.30, .90, .32, 1.10, 1.20),
)
TABLES = (
    "S2 Tables/Analog/Saw Drift J8.wav",
    "S2 Tables/Analog/SynStringSaw.wav",
    "S2 Tables/Analog/Saw Octaves Fading.wav",
    "S2 Tables/Analog/Saw to Square.wav",
    "Analog/PWM Genji.wav",
    "Analog/PWM Juno.wav",
    "Analog/Basic Shapes.wav",
    "S2 Tables/Analog/Saw Drift.wav",
)
NAMES = ("Aster", "Nova", "Zenith", "Sol", "Lumen", "Aeon", "Atlas", "Vega")


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def sources(root):
    found = []
    for p in sorted((root / "Presets" / "Packs").glob("Darren Porter*")):
        for f in sorted(p.rglob("*.SerumPreset")):
            if not any("lead" in x.lower() for x in f.relative_to(p).parts):
                continue
            try:
                raw = unpack_file(f)
                spec = extract_spec(raw.data)
                if spec.oscillators and spec.envelopes and spec.fx_chain:
                    found.append((f, raw, spec))
            except Exception as exc:
                print("Skipping reference:", f.name, exc)
    return found


def build(root, seed=1984):
    root = Path(root).expanduser().resolve(strict=True)
    import os
    os.environ["SERUM_TABLES_PATH"] = str(root / "Tables")
    os.environ["SERUM_SAMPLES_PATH"] = str(root / "Samples")
    refs = sources(root)
    if len(refs) < 4:
        raise RuntimeError("Need at least four readable signature lead references")
    tables = [t for t in TABLES if (root / "Tables" / t).is_file()]
    if not tables:
        tables = [k for k, v in SIMPLE_WAVETABLES.items()
                  if (root / "Tables" / v.relative_path).is_file()
                  and k in ("analog_basic", "analog_warm", "pwm", "default")]
    if not tables:
        raise RuntimeError("No verified installed lead wavetables")
    rng = Random(seed)
    rng.shuffle(refs)
    tests = root / "Presets" / "Test Banks"
    tests.mkdir(exist_ok=True)
    ids = [int(m.group(1)) for p in tests.iterdir()
           if p.is_dir() and (m := re.match(r"^(\d+)\s*-", p.name))]
    bank = tests / f"{max(ids, default=0)+1:03d} - Signature Trance 128"
    bank.mkdir()
    seen = set()
    rows = []
    for i in range(128):
        family, width, sustain, release, echo, hall = FAMILIES[i//8]
        name = f"{i+1:03d} - {family} {NAMES[i%8]}"
        errors = []
        for attempt in range(min(8, len(refs))):
            path, raw, ref = refs[(i*3+i//8+attempt) % len(refs)]
            try:
                oscs = [o.model_copy(deep=True) for o in ref.oscillators]
                active = [k for k,o in enumerate(oscs[:3]) if o.enabled]
                if not active:
                    raise ValueError("No active main oscillator")
                # Only replace tables on an identifiable wavetable engine.
                eligible = [k for k in active if not any(
                    getattr(oscs[k], attr, None) for attr in
                    ("sample_playback_source", "granular_source",
                     "spectral_source", "multisample_source", "sample_source"))]
                for k in active:
                    o = oscs[k]
                    if o.unison > 1:
                        o.detune = clamp(max(.06,o.detune)*width, .035,.48)
                    o.fine = clamp(o.fine + (k-1)*rng.choice((-5.,-3.,2.,4.)), -80.,80.)
                    if o.volume > .05:
                        o.volume = clamp(o.volume * rng.uniform(.76,1.08),.02,1.)
                if eligible:
                    k = eligible[(i+attempt)%len(eligible)]
                    o = oscs[k]
                    o.wavetable = tables[(i+i//8+attempt)%len(tables)]
                    o.table_position = (0., 18., 36., 64., 96., 128., 160., 210.)[i%8]
                    if family in ("Octave","Festival","Finale") and len(active)>1:
                        o.octave = 1. if k != active[0] else 0.
                    if family == "Unity":
                        o.unison = min(o.unison,5.)
                envs = [ref.envelopes[0].model_copy(deep=True)]
                envs[0].sustain = sustain
                envs[0].release = release
                envs[0].attack = (.025 if family in ("Silk","Dream","Cathedral") else .004)
                envs[0].decay = (.24 if family in ("Pulse","Laser","Tech") else .65)
                filters = [f.model_copy(deep=True) for f in ref.filters]
                for f in filters:
                    if f.enabled:
                        if family in ("Laser","Festival","Glass"):
                            f.cutoff = clamp(f.cutoff+.12,0.,.85)
                        elif family in ("Vintage","Dream","Silk"):
                            f.cutoff = clamp(f.cutoff*.82,0.,.85)
                        elif family == "Resonant":
                            f.resonance = clamp(f.resonance+18.,0.,65.)
                # Preserve topology, native extra fields, routing and curves.
                # Apply FX edits as a separate diff; if unsupported, keep native FX.
                units = [u.model_copy(deep=True) for u in ref.fx_chain]
                for u in units:
                    if u.type == "FXDelay" and u.wet > 0:
                        u.wet = clamp(u.wet*echo,8.,65.)
                    elif u.type == "FXReverb" and u.wet > 0:
                        u.wet = clamp(u.wet*hall,8.,65.)
                spec = PresetSpec(name=name, description="Signature trance variation",
                                  oscillators=oscs, envelopes=envs, filters=filters)
                data = apply_spec(raw.data, spec, only_changes=True)
                fx_changed = False
                try:
                    edited = apply_spec(data, PresetSpec(name=name, description="",
                                                         fx_chain=units), only_changes=True)
                    fx_changed = edited != data
                    data = edited
                except Exception:
                    pass
                if data == raw.data:
                    raise ValueError("No synthesis change")
                import cbor2
                digest = hashlib.sha256(cbor2.dumps(data,canonical=True)).hexdigest()
                if digest in seen:
                    raise ValueError("Duplicate native state")
                meta = dict(raw.metadata)
                meta["presetName"] = name
                meta["presetDescription"] = "Local signature-derived trance variation."
                dest = bank / (name + ".SerumPreset")
                pack_file(SerumPreset(metadata=meta,data=data),dest)
                seen.add(digest)
                rows.append(dict(name=name,source=str(path),status="written",
                                 table=oscs[eligible[(i+attempt)%len(eligible)]].wavetable
                                 if eligible else None,fx_changed=fx_changed))
                break
            except Exception as exc:
                errors.append(str(exc))
        else:
            rows.append(dict(name=name,status="failed",errors=errors))
    report = dict(bank=str(bank),references=len(refs),tables=tables,
                  written=len(seen),results=rows)
    report_dir = Path.home() / "Documents" / "SynthLab" / "Reports"
    report_dir.mkdir(parents=True,exist_ok=True)
    (report_dir / (bank.name+".json")).write_text(json.dumps(report,indent=2))
    print(json.dumps({k:v for k,v in report.items() if k!="results"},indent=2))
    for row in rows:
        if row["status"]!="written":
            print(row)
    return bank


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",default="/Library/Audio/Presets/Xfer Records/Serum 2 Presets")
    p.add_argument("--seed",type=int,default=1984)
    args = p.parse_args()
    build(args.root,args.seed)


if __name__ == "__main__":
    main()
