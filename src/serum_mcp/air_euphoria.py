"""Air & Euphoria: native DP architecture, factory tables, rendered selection."""
from __future__ import annotations
import argparse,json,os,re,shutil,subprocess,tempfile
from pathlib import Path
from collections import defaultdict
from random import Random
import numpy as np
from serum_mcp.preset.packer import unpack_file,pack_file,SerumPreset
from serum_mcp.preset.introspect import extract_spec
from serum_mcp.preset.mapping import apply_spec
from serum_mcp.generation.spec import PresetSpec
from serum_mcp.trance_arsenal import category
from serum_mcp.factory_trance import fingerprint
from serum_mcp.preset.schema import SIMPLE_WAVETABLES

# name, count, native source category, Ancore acoustic category
PLAN=[("Euphoric Leads",16,"Leads","LD"),("Progressive Leads",8,"Leads","LD"),
("Aggressive Leads",8,"Aggressive Leads","LD"),("Harmonic Leads",8,"Leads","LD"),
("Airy Plucks",16,"Plucks","PLK"),("Anthem Plucks",8,"Plucks","PLK"),
("Emotional Pads",12,"Pads","PD"),("Evolving Textures",8,"Textures","PD"),
("Chord Synths",8,"Leads","SY"),("Sequences and Gates",12,"Sequences","SQ"),
("Acids",8,"Acids","SQ"),("Midbasses",8,"Midbasses","BS"),
("Sub and Layer Basses",4,"Basses","BS"),("Trance Stabs",4,"Plucks","STAB")]
TABLES=["S2 Tables/Analog/Saw Drift J8.wav","S2 Tables/Analog/SynStringSaw.wav",
"S2 Tables/Analog/Saw Octaves Fading.wav","S2 Tables/Analog/Saw Alice.wav",
"S2 Tables/Analog/AT Perfourmer MKII.wav","S2 Tables/Analog/MWoog.wav",
"S2 Tables/Digital/Harmonic Squares.wav","Analog/Basic Shapes.wav",
"Analog/PWM Genji.wav","Analog/BS2 - Acid.wav","Digital/FMFM.wav",
"Vowel/DudaChoir.wav","S2 Tables/Analog/Saw Drift PR1.wav"]
WORDS="Aurora Solstice Halcyon Aether Polaris Reverie Opaline Celestia Meridian Luminance Vesper Astral Solara Nimbus Cirrus Elysium Ion Helix Nova Arc Zenith Aster Prism Borealis".split()
def clip(x,a,b): return max(a,min(b,x))
def key(s): return "".join(c.lower() for c in s if c.isalnum())
def render(renderer,src,dst,note):
    dst.mkdir(exist_ok=True)
    subprocess.run([renderer,str(src),str(dst),"--serum2","/Library/Audio/Plug-Ins/VST3/Serum2.vst3",
    "--note",str(note),"--velocity","110","--duration","6","--tail","5","--sample-rate","48000",
    "--bit-depth","24","--workers","2","--deterministic"],check=True)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",default="/Library/Audio/Presets/Xfer Records/Serum 2 Presets")
    p.add_argument("--renderer",default=str(Path.home()/"Documents/SynthLab/serum-render/.venv/bin/serum-render"))
    p.add_argument("--distance",type=float,default=.10)
    p.add_argument("--seed",type=int,default=721)
    a=p.parse_args()
    root=Path(a.root); os.environ["SERUM_TABLES_PATH"]=str(root/"Tables"); os.environ["SERUM_SAMPLES_PATH"]=str(root/"Samples")
    tables=[t for t in TABLES if (root/"Tables"/t).is_file()]
    if len(tables)<3: raise SystemExit("Not enough verified factory tables")
    groups=defaultdict(list)
    for pack in sorted((root/"Presets/Packs").glob("Darren Porter*")):
        for path in sorted(pack.rglob("*.SerumPreset")):
            c=category(path,pack)
            if not c: continue
            try:
                raw=unpack_file(path); s=extract_spec(raw.data)
                if not s.fx_chain or not s.envelopes: continue
                # Exclude non-wavetable engines and unknown/custom tables.
                def safe(o):
                    if not o.enabled: return True
                    if any(getattr(o,k,None) for k in ("custom_harmonics","sample_source","sample_playback_source","granular_source","spectral_source","multisample_source")): return False
                    t=o.wavetable.lstrip("/")
                    return t in SIMPLE_WAVETABLES or (t.startswith(("Analog/","Digital/","Spectral/","Vowel/","S2 Tables/")) and (root/"Tables"/t).is_file())
                if not all(safe(o) for o in s.oscillators[:3]): continue
                if any(u.type=="FXConv" for u in s.fx_chain): continue
                groups[c].append((path,raw,s))
                if c=="Leads" and any(w in path.stem.lower() for w in ("medusa","darudy","big room")): groups["Aggressive Leads"].append((path,raw,s))
            except Exception as e: print("Reference skipped",path.name,e)
    print("Usable DP sources:",{k:len(v) for k,v in groups.items()},flush=True)
    work=Path(tempfile.mkdtemp(prefix="air-euphoria-",dir=Path.home()/"Documents/SynthLab"))
    anc=Path.home()/"Documents/SynthLab/Ancore Reference Audio"
    benchmarks=defaultdict(list)
    for w in anc.rglob("*.wav"):
        try: benchmarks[w.stem.split("_")[0]].append(fingerprint(w))
        except Exception: pass
    print("Ancore audio benchmarks:",{k:len(v) for k,v in benchmarks.items()},flush=True)
    if not benchmarks: raise SystemExit("No usable Ancore reference WAVs")
    rng=Random(a.seed); selected=[]; report=[]
    for ci,(cat,count,source,ac) in enumerate(PLAN):
        refs=groups[source] or groups[{"Textures":"Pads","Sequences":"Leads","Midbasses":"Basses","Aggressive Leads":"Leads"}.get(source,source)]
        if not refs:
            print("Missing source",cat); continue
        src=work/f"{ci:02d}-Candidates"; src.mkdir()
        dst=work/f"{ci:02d}-Audio"; rows={}
        low=source in ("Basses","Midbasses","Acids")
        for i in range(count*5):
            path,raw,s=refs[i%len(refs)]; j=(i//len(refs)+ci)%12
            name=f"AE{ci:02d}X{i:03d}"
            try:
                osc=[o.model_copy(deep=True) for o in s.oscillators]
                active=[k for k,o in enumerate(osc[:3]) if o.enabled]
                if not active: continue
                k=active[j%len(active)]; o=osc[k]
                o.wavetable=tables[(i+ci*3)%len(tables)]
                o.table_position=(0,30,64,100,140,180,220,45,85,125,165,200)[j]
                o.unison=(1,3,5,7,9,2,4,6,8,11,1,3)[j] if not low else min(o.unison,3)
                o.detune=(.03,.08,.15,.22,.10,.04,.17,.06,.25,.13,.02,.09)[j] if o.unison>1 else 0.
                if len(active)>1:
                    q=osc[active[(j+1)%len(active)]]
                    q.volume=clip(q.volume*(.65,1.15,.85,1.35)[j%4],.04,.85)
                    if not low: q.octave=(0,1,-1,0)[j%4]
                    if cat=="Chord Synths": q.semitone=(7,5,0,12)[j%4]
                if j in (2,5,8,11):
                    o.warp_mode=("sync","kPD_OSC","bend","fm")[j//3]
                    o.warp_amount=(.13,.22,.34,.09)[j//3]
                env=[e.model_copy(deep=True) for e in s.envelopes]
                e=env[0]
                if "Pad" in cat or "Texture" in cat:
                    e.attack=(.18,.45,.85,1.6)[j%4]; e.release=(1.4,2.2,3.2,4.5)[j%4]; e.sustain=.85
                elif "Pluck" in cat or "Stab" in cat:
                    e.attack=.003; e.decay=(.22,.42,.68,.95)[j%4]; e.sustain=(.05,.14,.25,.10)[j%4]; e.release=(.42,.65,.95,1.3)[j%4]
                elif not low:
                    e.attack=(.004,.012,.035,.065)[j%4]; e.sustain=max(.72,e.sustain); e.release=(.45,.7,1.,1.4)[j%4]
                else: e.release=max(e.release,.10 if source=="Acids" else .055)
                if len(env)>1: env[1].decay=clip(env[1].decay*(.65+j*.13),.06,12.)
                filters=[f.model_copy(deep=True) for f in s.filters]
                for f in filters:
                    if f.enabled: f.cutoff=clip(f.cutoff+(-.09,.03,.12,.20)[j%4],.02,.95)
                data=apply_spec(raw.data,PresetSpec(name=name,description="Air and Euphoria",oscillators=osc,envelopes=env,filters=filters),only_changes=True)
                units=[u.model_copy(deep=True) for u in s.fx_chain]
                for u in units:
                    if u.type=="FXDelay" and u.wet>0 and not (low and source!="Acids"):
                        u.wet=clip(u.wet*1.25,max(18,u.wet),max(55,u.wet))
                    if u.type=="FXReverb" and u.wet>0 and not (low and source!="Acids"):
                        u.wet=clip(u.wet*1.35,max(22,u.wet),max(65,u.wet))
                # Do not rebuild unsupported native topology if mapping fails.
                try: data=apply_spec(data,PresetSpec(name=name,description="",fx_chain=units),only_changes=True)
                except Exception: pass
                meta=dict(raw.metadata); meta.update(presetName=name,presetDescription="Local DP signature development")
                dest=src/(name+".SerumPreset"); pack_file(SerumPreset(metadata=meta,data=data),dest)
                rows[key(name)]=(dest,path)
            except Exception as ex: print("Candidate failed",name,str(ex),flush=True)
        if not rows: continue
        render(a.renderer,src,dst,48 if low else 60)
        pool=[]
        for w in dst.rglob("*.wav"):
            if key(w.stem) not in rows: continue
            try:
                v=fingerprint(w)
                targets=benchmarks.get(ac,[])
                # Acoustic affinity only: references rendered at MIDI 60.
                affinity=min((float(np.linalg.norm(v-t)) for t in targets),default=.5) if not low else .5
                pool.append((*rows[key(w.stem)],v,affinity))
            except Exception: pass
        n=0
        while pool and n<count:
            def distance(row): return min((float(np.linalg.norm(row[2]-q[2])) for q in selected),default=1.)
            best=max(pool,key=lambda row: distance(row)-.15*row[3])
            d=distance(best)
            if d<a.distance: break
            selected.append((*best,cat,d)); pool=[q for q in pool if q[0]!=best[0]]; n+=1
        print(cat,n,"of",count,flush=True)
    if not selected: raise SystemExit("No sounds passed; candidates retained in "+str(work))
    tests=root/"Presets/Test Banks"; tests.mkdir(exist_ok=True)
    ids=[int(m[1]) for d in tests.iterdir() if d.is_dir() and (m:=re.match(r"^(\d+) -",d.name))]
    bank=tests/f"{max(ids,default=0)+1:03d} - Air and Euphoria"
    bank.mkdir()
    for n,(dest,ref,v,affinity,cat,d) in enumerate(selected,1):
        folder=bank/cat; folder.mkdir(exist_ok=True)
        name=f"{n:03d} - {WORDS[(n-1)%len(WORDS)]} {cat} {(n-1)//len(WORDS)+1}"
        raw=unpack_file(dest); meta=dict(raw.metadata); meta["presetName"]=name
        pack_file(SerumPreset(metadata=meta,data=raw.data),folder/(name+".SerumPreset"))
        report.append(dict(name=name,category=cat,source=str(ref),nearest_distance=d,reference_distance=affinity))
    (work/"report.json").write_text(json.dumps(report,indent=2))
    print("Installed",len(selected),"of 128",bank,"Report:",work/"report.json",flush=True)
if __name__=="__main__": main()
