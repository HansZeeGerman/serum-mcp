"""R2R flavour bank planner: role-aware synthesis, FX and modulation.

This is a deterministic design engine, not an audio-trained model. The MCP
client interprets natural language into a flavour, role mix and BPM. Native
writing delegates to the existing validated Serum 2 writer.
"""
from __future__ import annotations

import json
import random
from uuid import uuid4
from typing import Literal

from serum_mcp.generation.spec import PresetSpec
from serum_mcp.tools.generate_preset import generate_preset
from serum_mcp.tools._naming import sanitize_subfolder
from serum_mcp import config

Flavour = Literal["uplifting", "tech_trance", "acid_techno", "melodic_techno"]
Role = Literal["acid", "gate", "bass", "lead", "pluck", "pad", "stab"]
# Values are design priors, not measured reference-track statistics.
PROFILES = {
    "uplifting": dict(bpm=140, drive=24, space=24, feedback=31, width=0.14, tone=0.08),
    "tech_trance": dict(bpm=140, drive=51, space=11, feedback=23, width=0.08, tone=0.00),
    "acid_techno": dict(bpm=138, drive=65, space=8, feedback=26, width=0.04, tone=-0.04),
    "melodic_techno": dict(bpm=126, drive=31, space=22, feedback=35, width=0.10, tone=-0.07),
}
# Different structures, not merely different wet amounts. The gate curves
# repeat each beat using the upstream documented default quarter-note sync.
GATES = (
    (1, 0, .8, 0), (1, .45, 0, .8), (0, 1, 0, .7),
    (.35, .7, 1, 0), (1, 0, 0, .85), (1, .8, .3, 0),
)
PALETTES = {
    "acid": ("acid", "analog_mini", "analog_basic", "pwm"),
    "gate": ("default", "analog_warm", "pwm", "harmonic_smooth"),
    "bass": ("analog_mini", "acid", "analog_warm", "pwm"),
    "lead": ("default", "analog_warm", "pwm", "digital_fm"),
    "pluck": ("analog_basic", "digital_fm", "harmonic_smooth", "pwm"),
    "pad": ("harmonic_smooth", "analog_warm", "pwm", "dying_sine"),
    "stab": ("analog_mini", "digital_fm", "pwm", "analog_warm"),
}
LABELS = {"acid":"AC", "gate":"GT", "bass":"BA", "lead":"LD",
          "pluck":"PL", "pad":"PD", "stab":"ST"}
NAMES = ("Circuit", "Voltage", "Halo", "Vector", "Flux", "Signal",
         "Prism", "Current", "Vortex", "Orbit", "Pulse", "Phase")
def clamp(v, lo, hi):
    return max(lo, min(hi, v))

def curve(values, ramp=False):
    points = [{"x":0., "y":values[0]}]
    for i, y in enumerate(values):
        end = (i+1)/len(values)
        # Tiny non-zero transitions avoid duplicate x coordinates and hard edges.
        points.append({"x":end-.012, "y":y if not ramp else min(1., y+.20)})
        points.append({"x":end, "y":values[(i+1)%len(values)]})
    return points

def route(source, destination, amount, bipolar=False):
    return dict(source=source, destination=destination, amount=amount, bipolar=bipolar)

def fx(kind, wet, **params):
    return dict(type=kind, wet=wet, params=params)

def make_spec(flavour: Flavour, role: Role, index: int, bpm: float, seed: int):
    p = PROFILES[flavour]
    rng = random.Random(f"{seed}:{flavour}:{role}:{index}")
    variant = index % len(PALETTES[role])
    table = PALETTES[role][variant]
    mono = role in ("acid", "bass")
    rhythmic = role == "gate"
    tight = role in ("acid","bass","stab","pluck")
    # Alternating waveform palette, articulation, FX topology and rhythmic shape.
    osc = [dict(wavetable=table, volume=.58 if mono else .50, unison=1 if mono else (3,5,7,3)[variant],
                detune=0 if mono else p["width"], filter_routing="filter")]
    if not mono:
        osc.append(dict(wavetable=PALETTES[role][(variant+1)%4], volume=.30,
                        octave=1 if variant%2==0 and role!="pad" else 0,
                        unison=3, detune=p["width"]*.65, filter_routing="filter"))
    cutoff = clamp({"acid":.32,"bass":.27,"gate":.53,"lead":.56,"pluck":.44,
                    "pad":.43,"stab":.40}[role]+p["tone"]+rng.uniform(-.035,.035),.12,.80)
    res = (56+variant*6 if role=="acid" else 12+variant*5)
    filt = [dict(type="moog_lowpass_24" if mono else "lowpass_12",
                 cutoff=cutoff,resonance=res,drive=p["drive"]*.35)]
    amp = dict(attack=.20 if role=="pad" else .004,
               decay={"acid":.16,"bass":.14,"gate":.40,"lead":.32,"pluck":.24,"pad":2.0,"stab":.18}[role],
               sustain=0.12 if role in ("pluck","stab") else (.65 if role=="acid" else .82),
               release=.75 if role=="pad" else (.035 if mono else .12))
    env = [amp,dict(attack=.001,decay=(.09+.045*variant if mono else .25+.12*variant),sustain=.05,release=.07)]
    lfos = []
    mods = [route("env1","filter0.cutoff",33 if role=="acid" else 12),
            route("velocity","filter0.cutoff",13 if role=="acid" else 5),
            route("macro0","filter0.cutoff",22),route("macro1","filter0.resonance",13)]
    macros = [dict(name=n,value=0) for n in ("OPEN","BITE","MOTION","SPACE")]
    if rhythmic:
        pattern = GATES[index%len(GATES)]
        lfos.append(dict(mode="Retrig",beat_sync=True,rate=0,curve=curve(pattern,variant==3)))
        # Inverse curve + negative modulation keeps nominal oscillator gain
        # unchanged on open steps and attenuates on closed steps.
        lfos[0]["curve"] = curve(tuple(1-y for y in pattern),variant==3)
        for n in range(len(osc)):
            mods.append(route("lfo0",f"oscillator{n}.volume",-90,False))
        mods.append(route("macro2","filter0.cutoff",12,False))
    else:
        pattern = GATES[index%len(GATES)] if role=="acid" else (.2,.8,.45,.65)
        lfos.append(dict(mode="Retrig",beat_sync=True,rate=0,curve=curve(pattern)))
        mods.append(route("lfo0","filter0.cutoff",12 if role=="acid" else 5,False))
        mods.append(route("macro2","lfo0.rate",10,False))
    chain = []
    # Dry tone shaping before ambience; bass stays essentially dry/mono.
    if role in ("acid","bass","stab") or flavour in ("tech_trance","acid_techno"):
        chain.append(fx("FXDistortion",70 if mono else 30,
                        kParamMode=("kOverdrive","kDiode1","kSoftClip","kTapeSat")[variant],
                        kParamDrive=p["drive"]+variant*3))
        mods.append(route("macro1","fx0.wet",15))
    if role in ("gate","lead","pad"):
        if variant%2:
            chain.append(fx("FXPhaser",12+variant*3,kParamRate=.23,kParamDepth=32.,kParamFeedback=12.))
        else:
            chain.append(fx("FXChorus",14+variant*3,kParamRate=.32,kParamDepth=9.,kParamFilt=1800.))
    chain.append(fx("FXEQ",100,kParamFreq1=180. if mono else 330.,
                    kParamGain1=-1.5 if mono else -3.,kParamFreq2=4700.,kParamGain2=-1.5))
    chain.append(fx("FXComp",65,kParamRatio=2.5,kParamAttack=14.,kParamRelease=95.,
                    kParamThresh=.50,kParamMakeup=1.))
    if role!="bass":
        # Upstream calibrated literal seconds, not host sync. A tempo change
        # requires regenerating this bank or adjusting the delay in Serum.
        beat=60./bpm
        delay_index=len(chain)
        chain.append(fx("FXDelay",10 if role=="acid" else 17,
                        kParamBeatSync=0.,kParamTimeL=min(.34,beat*.5),
                        kParamTimeR=min(.32,beat*(.75 if bpm>=141 else .5)),kParamFeedback=p["feedback"],kParamFreq=4200.))
        mods.append(route("macro3",f"fx{delay_index}.wet",18))
        verb_index=len(chain)
        chain.append(fx("FXReverb",p["space"]*(.45 if tight else 1.),
                        kParamType="kVintage" if tight else "kHall",
                        kParamSize=32. if tight else 68.,kParamDelay=18. if tight else 32.,
                        kParamWidth=65. if mono else 100.))
        mods.append(route("macro3",f"fx{verb_index}.wet",17))
    else:
        # A useful fourth macro for a dry bass, no fake spatial control.
        macros[3]["name"]="WEIGHT"
        mods.append(route("macro3","filter0.drive",12))
    arp = None
    if role=="acid" and index%3 != 2:
        motifs = (
            (0,0,None,12,0,0,7,None,0,12,0,0,None,3,0,7),
            (0,None,0,7,0,12,None,0,0,3,None,0,12,0,7,None),
            (0,0,1,None,0,12,0,7,None,0,1,0,7,None,12,0),
        )
        notes = motifs[index%len(motifs)]
        arp = dict(shape="pattern",rate=.5,gate=85.,pattern_step_beats=.25,
                   pattern_length_beats=4.,pattern=[
                    dict(step=i,note_offset=n,length_steps=1.15 if i in (3,9) and i<15 and notes[i+1] is not None else .72)
                    for i,n in enumerate(notes) if n is not None])
    # Native preset names are unique within each role, seeded variant bank.
    return PresetSpec.model_validate(dict(
        name=f"{LABELS[role]} - R2R {NAMES[index%len(NAMES)]} {index+1:03d}",
        description=f"{flavour} {role}, {bpm:g} BPM delay calibration; original palette {table}.",
        oscillators=osc,filters=filt,envelopes=env,lfos=lfos,macros=macros,
        fx_chain=chain,mod_routes=mods,arp=arp,
        **{"global":dict(mono=mono,portamento_time=.065 if role=="acid" else 0.,
                         master_volume=.32,poly_count=8,limit_same_note_polyphony=True)}
    ))

def plan_bank(flavour: Flavour, roles: dict[str,int], bpm: float | None = None, seed: int = 1):
    if flavour not in PROFILES:
        raise ValueError("Unknown flavour")
    bpm = PROFILES[flavour]["bpm"] if bpm is None else bpm
    if not 120 <= bpm <= 150:
        raise ValueError("BPM must be between 120 and 150")
    if not roles or any(r not in PALETTES or type(n) is not int or n < 1 for r,n in roles.items()):
        raise ValueError("Provide positive counts for known roles")
    if sum(roles.values()) > 200:
        raise ValueError("Maximum 200 presets per batch")
    return [make_spec(flavour,r,i,bpm,seed) for r,n in roles.items() for i in range(n)]

def flavour_bank(flavour: Flavour, roles: dict[str,int], bpm: float | None = None,
                 seed: int = 1, dry_run: bool = True) -> str:
    specs = plan_bank(flavour,roles,bpm,seed)
    if dry_run:
        return json.dumps({"status":"planned","count":len(specs),
                           "specs":[s.model_dump(by_alias=True) for s in specs]})
    # Fresh destination for each run, no overwriting previous banks.
    folder = "R2R-"+flavour+"-"+uuid4().hex[:12]
    safe = sanitize_subfolder(folder)
    (config.get_presets_dir()/safe).mkdir(parents=True,exist_ok=False)
    results=[]
    for spec in specs:
        try:
            results.append({"name":spec.name,"status":"written","result":generate_preset(spec,subfolder=folder)})
        except Exception as e:
            results.append({"name":spec.name,"status":"failed","error":str(e)})
    return json.dumps({"status":"complete" if all(r["status"]=="written" for r in results) else "partial",
                       "folder":folder,"written":sum(r["status"]=="written" for r in results),
                       "count":len(specs),"results":results})
