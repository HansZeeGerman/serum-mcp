"""Render original DP references and create longer, fully processed variations."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import cbor2
import numpy as np

from serum_mcp.factory_trance import fingerprint
from serum_mcp.generation.spec import PresetSpec
from serum_mcp.preset.mapping import apply_spec
from serum_mcp.preset.packer import SerumPreset, pack_file
from serum_mcp.signature_128 import sources

TABLES = (
    "S2 Tables/Analog/Saw Drift J8.wav",
    "S2 Tables/Analog/SynStringSaw.wav",
    "S2 Tables/Analog/Saw Alice.wav",
    "S2 Tables/Analog/Saw Drift PR1.wav",
    "S2 Tables/Analog/Saw Octaves Fading.wav",
    "S2 Tables/Analog/AT Perfourmer MKII.wav",
    "S2 Tables/Digital/Harmonic Squares.wav",
    "S2 Tables/Analog/MWoog.wav",
)
# Different musical intentions. Preserve original modulation and native FX.
STYLES = (
    ("Cathedral", .8, 1.0, 1.35, 1.2),
    ("Euphoria", .65, .85, 1.2, 1.15),
    ("Voltage", .42, .7, 1.05, 1.05),
    ("Afterglow", 1.2, 1.3, 1.4, 1.35),
    ("Prism", .55, .9, 1.25, 1.1),
    ("Obsidian", .48, .8, 1.15, 1.0),
    ("Horizon", .9, 1.15, 1.35, 1.25),
    ("Ascension", .7, 1., 1.2, 1.2),
)

def clamp(x,lo,hi):
    return max(lo,min(hi,x))

def render(renderer, source, dest):
    dest.mkdir(parents=True,exist_ok=True)
    subprocess.run([renderer,str(source),str(dest),
        "--serum2","/Library/Audio/Plug-Ins/VST3/Serum2.vst3",
        "--note","60","--velocity","110","--duration","6","--tail","5",
        "--sample-rate","48000","--bit-depth","24","--workers","2",
        "--deterministic"],check=False)

def key(s):
    return "".join(c.lower() for c in s if c.isalnum())

def vectors(folder):
    result={}
    for p in folder.rglob("*.wav"):
        try:
            result[key(p.stem)]=(p,fingerprint(p))
        except Exception as e:
            print("Audio rejected",p.name,e)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",default="/Library/Audio/Presets/Xfer Records/Serum 2 Presets")
    p.add_argument("--renderer",default=str(Path.home()/"Documents/SynthLab/serum-render/.venv/bin/serum-render"))
    p.add_argument("--count",type=int,default=32)
    p.add_argument("--distance",type=float,default=.12)
    a=p.parse_args()
    root=Path(a.root)
    os.environ["SERUM_TABLES_PATH"]=str(root/"Tables")
    os.environ["SERUM_SAMPLES_PATH"]=str(root/"Samples")
    tables=[t for t in TABLES if (root/"Tables"/t).is_file()]
    if not tables:
        raise RuntimeError("No confirmed factory tables")
    refs=sources(root)
    # Exclude sample-dependent or third-party table references entirely.
    def factory_only(spec):
        for o in spec.oscillators[:3]:
            if not o.enabled:
                continue
            if any(getattr(o,k,None) for k in ("sample_source","sample_playback_source",
                    "granular_source","spectral_source","multisample_source","custom_harmonics")):
                return False
            if "packs/" in o.wavetable.lower() or "synthlab" in o.wavetable.lower():
                return False
        return True
    refs=[r for r in refs if factory_only(r[2])]
    if not refs:
        raise RuntimeError("No eligible factory-based DP references")
    work=Path.home()/"Documents/SynthLab"/"Signature Sessions"
    work.mkdir(parents=True,exist_ok=True)
    from uuid import uuid4
    work=work/uuid4().hex[:10]
    originals=work/"References"
    candidates=work/"Candidates"
    originals.mkdir(parents=True)
    candidates.mkdir()
    for i,(path,raw,ref) in enumerate(refs):
        shutil.copy2(path,originals/f"REF{i:03d}.SerumPreset")
    render(a.renderer,originals,work/"Reference Audio")
    refvec=vectors(work/"Reference Audio")
    rows={}
    seen=set()
    for i,(path,raw,ref) in enumerate(refs):
        for j,(style,release,decay,echo,hall) in enumerate(STYLES):
            name=f"DP{i:03d}-{j:02d}-{style}"
            try:
                oscs=[o.model_copy(deep=True) for o in ref.oscillators]
                active=[k for k,o in enumerate(oscs[:3]) if o.enabled]
                if not active:
                    continue
                # Different spectral roles, not simply detune variations.
                k=active[j%len(active)]
                o=oscs[k]
                o.wavetable=tables[(i+j)%len(tables)]
                o.table_position=(0.,32.,90.,140.,64.,180.,110.,45.)[j]
                if len(active)>1:
                    q=oscs[active[(j+1)%len(active)]]
                    if j in (1,4,7):
                        q.octave=1.
                    elif j in (2,5):
                        q.unison=min(q.unison,3.)
                    q.volume=clamp(q.volume*(.65 if j%2 else 1.15),0.,1.)
                if o.warp_mode=="kPD_OSC":
                    o.warp_amount=clamp(o.warp_amount+(.08 if j%2 else -.05),0.,.65)
                envs=[e.model_copy(deep=True) for e in ref.envelopes]
                envs[0].release=max(envs[0].release,release)
                envs[0].decay=max(envs[0].decay,decay)
                envs[0].sustain=max(envs[0].sustain,.68)
                if len(envs)>1:
                    envs[1].decay=clamp(envs[1].decay*(.75+j*.17),.08,32.)
                filters=[f.model_copy(deep=True) for f in ref.filters]
                for f in filters:
                    if f.enabled:
                        f.cutoff=clamp(f.cutoff+(.08 if j in (1,2,4,7) else -.025),0.,1.)
                data=apply_spec(raw.data,PresetSpec(name=name,description="",
                    oscillators=oscs,envelopes=envs,filters=filters),only_changes=True)
                units=[u.model_copy(deep=True) for u in ref.fx_chain]
                for u in units:
                    if u.type=="FXDelay" and u.wet>0:
                        u.wet=clamp(u.wet*echo, u.wet, max(u.wet,65.))
                    elif u.type=="FXReverb" and u.wet>0:
                        u.wet=clamp(u.wet*hall,u.wet,max(u.wet,65.))
                try:
                    data=apply_spec(data,PresetSpec(name=name,description="",fx_chain=units),only_changes=True)
                except Exception as e:
                    print("Keeping native FX unchanged",name,e)
                digest=hashlib.sha256(cbor2.dumps(data,canonical=True)).hexdigest()
                if digest in seen or data==raw.data:
                    continue
                meta=dict(raw.metadata)
                meta.update(presetName=name,presetDescription="DP signature creative study")
                dest=candidates/(name+".SerumPreset")
                pack_file(SerumPreset(metadata=meta,data=data),dest)
                seen.add(digest)
                rows[key(name)]=(dest,i,style)
            except Exception as e:
                print("Candidate failed",name,e)
    render(a.renderer,candidates,work/"Candidate Audio")
    audio=vectors(work/"Candidate Audio")
    pool=[]
    for k,(dest,i,style) in rows.items():
        if k not in audio or key(f"REF{i:03d}") not in refvec:
            continue
        wav,v=audio[k]
        d=float(np.linalg.norm(v-refvec[key(f"REF{i:03d}")][1]))
        if .065<=d<=.72:
            pool.append((dest,i,style,v,d))
    # Greedy farthest-point selection, with a minimum distance from all
    # previously accepted candidates. No near-duplicate padding.
    picked=[]
    while pool and len(picked)<a.count:
        def score(row):
            return min((float(np.linalg.norm(row[3]-q[3])) for q in picked),default=row[4])
        best=max(pool,key=score)
        if picked and score(best)<a.distance:
            break
        picked.append(best)
        pool=[q for q in pool if q[0]!=best[0]]
    if not picked:
        raise SystemExit(f"No candidates passed; audio and sources retained in {work}")
    tests=root/"Presets/Test Banks"
    tests.mkdir(exist_ok=True)
    ids=[int(m[1]) for d in tests.iterdir() if d.is_dir() and (m:=re.match(r"^(\d+) -",d.name))]
    bank=tests/f"{max(ids,default=0)+1:03d} - DP Signature Cinematic"
    bank.mkdir()
    report=[]
    for n,(dest,i,style,v,d) in enumerate(picked,1):
        target=bank/f"{n:03d} - {style} {i+1:02d}.SerumPreset"
        shutil.copy2(dest,target)
        report.append(dict(preset=target.name,reference=str(refs[i][0]),distance=d))
    (work/"report.json").write_text(json.dumps(report,indent=2))
    print("Installed",len(picked),"presets:",bank)
    print("Original and candidate WAVs:",work)

if __name__=="__main__":
    main()
