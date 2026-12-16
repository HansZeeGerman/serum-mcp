"""Persistent user-approved Loopcloud reference processing recipes, local only."""
from __future__ import annotations
import argparse
import json
import os
import re
from pathlib import Path
from collections import defaultdict
from serum_mcp.preset.packer import unpack_file
from serum_mcp.preset.introspect import extract_spec
from serum_mcp.generation.spec import PresetSpec
from serum_mcp.tools.generate_preset import generate_preset
from serum_mcp.factory_trance import RECIPES, design
from serum_mcp.preset.schema import FX_PARAMS

# User-selected menu references, matched by filename stem, not metadata name.
REFERENCES = {
 "acid": ("HL_OT_ACID_136_", "HL_PTC_ACID_SYNTH_", "HL_PTS_ACID_", "HL_TP_ACID_", "SS2P_Acid_"),
 "lead": ("HL_MHTSP_LEAD_AHEAD", "HL_OT_LEAD_", "HL_PTC_SYNTH_LEAD_", "HL_PTS_LEAD_", "HL_TP_LEAD_", "SS2P_Lead_", "Synth_Lead_126_HL_MTL_016"),
 "bass": ("Bass_126_HL_MTL_", "HL_OT_SUB_BASS_", "HL_TP_BASS_", "SS2P_Bass_", "HL_PTS_SYNTH_BASSLINE_EARTH"),
 "pluck": ("HL_OT_PLUCK_", "HL_PTC_SYNTH_PLUCK_", "HL_TP_PLUCK_"),
 "pad": ("HL_PTC_SYNTH_PAD_FLORIUM", "HL_TP_PAD_MIRROR"),
 "sequence": ("HL_MHTSP_ARP_SKIN", "SS2P_SEQ_11", "Synth_Arp_126_HL_MTL_015"),
 "texture": ("HL_ATM_SYNTH_LOOP_", "SS2P_Atmosphere_", "HL_PTC_VOX_", "HL_PTS_VOX_", "SS2P_Vox_Synth_"),
 "keys": ("SS2P_FM_Synth_",),
 "stab": ("HL_MHTSP_STAB_",),
 "fx": ("HL_OT_RISER_",),
}
COUNTS={"lead":24,"acid":20,"bass":12,"pluck":12,"pad":8,"sequence":12,"texture":8,"keys":8,"stab":8,"fx":8,"gate":8}
NAMES={"lead":"Peak Time Anthems","acid":"Psychedelic Acids","bass":"Driving Low End","pluck":"Spatial Plucks","pad":"Expansive Pads","sequence":"Hypnotic Sequences","texture":"Evolving Atmospheres","keys":"FM Melodics","stab":"Tech Stabs","fx":"Transitions","gate":"Rhythmic Gates"}
SAFE={"FXDistortion","FXEQ","FXComp","FXDelay","FXReverb","FXHyperD","FXChorus","FXPhaser","FXFlanger","FXUtils"}
def scan(root):
    refs=defaultdict(list)
    for path in sorted((root/"Presets/Loopcloud/Loopcloud 1").rglob("*")):
        if path.suffix.lower()!=".serumpreset": continue
        role=next((r for r,prefixes in REFERENCES.items() if any(path.stem.lower().startswith(p.lower()) for p in prefixes)),None)
        if role is None: continue
        try:
            s=extract_spec(unpack_file(path).data)
            refs[role].append(dict(path=str(path),fx=[u.model_dump(mode="json") for u in s.fx_chain],envelopes=[e.model_dump() for e in s.envelopes],mod_routes=[m.model_dump() for m in s.mod_routes]))
        except Exception as e: print("Reference skipped",path.name,e)
    return refs

def transfer(base,ref,role):
    # Transfer only supported FX parameters; no external IRs, samples or curves.
    chain=[]
    for u in ref["fx"]:
        kind=u["type"]
        if kind not in SAFE or u["rack"]!=0: continue
        params={}
        for k,v in u["params"].items():
            d=FX_PARAMS.get(kind,{}).get(k)
            if d is None: continue
            if isinstance(v,(int,float)):
                lo=getattr(d,"min",None); hi=getattr(d,"max",None)
                if lo is not None and v<lo or hi is not None and v>hi: continue
            elif isinstance(v,str):
                allowed=getattr(d,"enum_values",None)
                if allowed and v not in allowed: continue
            params[k]=v
        chain.append(dict(type=kind,wet=u["wet"],params=params))
    # Keep the original synthesized fallback for unsupported or sparse chains.
    if len(chain)<2: return base
    spec=base.model_dump(by_alias=True)
    spec["fx_chain"]=chain
    spec["mod_routes"]=[m for m in spec["mod_routes"] if not m["destination"].startswith("fx")]
    if role not in ("bass","acid"):
        for typ,minwet in (("FXDelay",22),("FXReverb",24)):
            if not any(u["type"]==typ for u in chain):
                fallback=next((u.model_dump() for u in base.fx_chain if u.type==typ),None)
                if fallback: chain.append(fallback)
            for u in chain:
                if u["type"]==typ and u["wet"]>0: u["wet"]=max(minwet,u["wet"])
        spec["envelopes"][0]["release"]=max(.35,spec["envelopes"][0]["release"])
        if role in ("lead","gate","pad","texture"):
            spec["envelopes"][0]["sustain"]=max(.72,spec["envelopes"][0]["sustain"])
    for i,u in enumerate(chain):
        if u["type"]=="FXDelay": spec["mod_routes"].append(dict(source="macro2",destination=f"fx{i}.wet",amount=15))
        if u["type"]=="FXReverb": spec["mod_routes"].append(dict(source="macro3",destination=f"fx{i}.wet",amount=18))
    return PresetSpec.model_validate(spec)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--root",default="/Library/Audio/Presets/Xfer Records/Serum 2 Presets")
    p.add_argument("--seed",type=int,default=811)
    a=p.parse_args()
    root=Path(a.root)
    os.environ["SERUM_TABLES_PATH"]=str(root/"Tables")
    refs=scan(root)
    knowledge=Path.home()/"Documents/SynthLab/Knowledge"
    knowledge.mkdir(parents=True,exist_ok=True)
    (knowledge/"preferred-loopcloud-processing.json").write_text(json.dumps(dict(refs),indent=2))
    print("Matched preferred references:",{k:len(v) for k,v in refs.items()})
    if not refs: raise SystemExit("No matching native references found")
    tests=root/"Presets/Test Banks"
    tests.mkdir(exist_ok=True)
    ids=[int(m[1]) for d in tests.iterdir() if d.is_dir() and (m:=re.match(r"^(\d+) -",d.name))]
    bank=tests/f"{max(ids,default=0)+1:03d} - Trance Processing Lab"
    bank.mkdir()
    report=[]
    n=0
    for role,count in COUNTS.items():
        pool=[r for r in RECIPES if r[1]==role]
        if not pool: pool=[r for r in RECIPES if r[1]==("lead" if role=="stab" else "texture")]
        reference=refs.get(role) or refs.get("sequence" if role=="gate" else role) or []
        folder=bank/NAMES[role]
        folder.mkdir()
        os.environ["SERUM_PRESETS_PATH"]=str(folder)
        for i in range(count):
            n+=1
            recipe=pool[i%len(pool)]
            try:
                base=design(recipe,(i//len(pool))%8,a.seed,140.)
                ref=reference[i%len(reference)] if reference else None
                spec=transfer(base,ref,role) if ref else base
                spec.name=f"{n:03d} - {role.upper()} {base.name.split(' - ')[-1]}"
                result=generate_preset(spec)
                report.append(dict(name=spec.name,reference=ref["path"] if ref else None,status="written",result=result))
            except Exception as e:
                report.append(dict(number=n,role=role,status="failed",error=str(e)))
                print("Failed",n,role,e)
        if not any(folder.iterdir()): folder.rmdir()
    (knowledge/"processing-lab-last-report.json").write_text(json.dumps(report,indent=2))
    print("Installed",sum(r["status"]=="written" for r in report),"of",n,bank)

if __name__=="__main__":
    main()
