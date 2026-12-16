"""Factory-only original trance bank with audio-based diversity screening."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import tempfile
import wave
from pathlib import Path
from random import Random

import numpy as np

from serum_mcp.generation.flavour import fx, route
from serum_mcp.generation.spec import PresetSpec
from serum_mcp.tools.generate_preset import generate_preset

# Distinct synthesis roles rather than small perturbations of a shared patch.
# name, role, primary table, secondary table, filter, cutoff, attack, decay,
# sustain, release, unison, warp, warp amount, saturation, delay, hall
RECIPES = (
    ("Anthem", "lead", "analog_basic", "analog_warm", "moog_lowpass_12", .64,.006,.6,.85,.22,12,"bend",.02,12,34,38),
    ("Silk", "lead", "pwm", "analog_warm", "lowpass_12", .53,.035,.8,.9,.38,7,"pwm",.16,8,32,45),
    ("Laser", "lead", "digital_fm", "analog_basic", "bandpass_12", .59,.001,.22,.45,.12,3,"sync",.25,34,22,18),
    ("Venom", "lead", "analog_mini", "acid", "DirtyMg", .48,.002,.25,.65,.09,1,"bend",.35,78,28,17),
    ("Razor", "lead", "acid", "digital_fm", "bandpass_24", .56,.001,.15,.6,.08,2,"fold",.24,66,20,13),
    ("Vowel", "lead", "pwm", "harmonic_smooth", "formant", .48,.004,.4,.68,.18,3,"pwm",.3,45,35,25),
    ("303", "acid", "acid", None, "LadderAcid", .16,.001,.13,.25,.04,1,"bend",.05,75,34,15),
    ("Squelch", "acid", "analog_mini", None, "moog_lowpass_12", .25,.001,.23,.15,.06,1,"sync",.15,85,28,20),
    ("Psy", "acid", "digital_fm", "acid", "bandpass_12", .42,.001,.08,.12,.035,1,"fold",.2,56,26,12),
    ("Roll", "bass", "analog_mini", None, "moog_lowpass_24", .22,.001,.13,.16,.025,1,"bend",.06,24,0,0),
    ("Reese", "bass", "analog_warm", "analog_basic", "lowpass_12", .37,.005,.45,.75,.08,5,"bend",.08,38,0,0),
    ("Organ", "bass", "harmonic_smooth", "warm_sub", "lowpass_12", .44,.001,.22,.3,.06,1,"am",.08,15,0,0),
    ("Womp", "midbass", "digital_fm", "analog_mini", "DirtyMg", .33,.001,.3,.45,.06,2,"fold",.24,55,12,5),
    ("Torque", "midbass", "pwm", "analog_basic", "bandpass_12", .39,.002,.15,.5,.07,3,"sync",.22,48,12,8),
    ("Pizz", "pluck", "harmonic_smooth", "analog_basic", "lowpass_12", .56,.001,.16,0,.13,1,"bend",.03,8,35,26),
    ("Glass", "pluck", "fm_piano", "harmonic_smooth", "highpass_12", .22,.001,.35,0,.25,2,"bend",.02,6,42,40),
    ("Guitar", "pluck", "harmonic_smooth", "pwm", "lowpass_12", .58,.002,.32,0,.15,1,"am",.08,15,30,25),
    ("Pulse", "sequence", "analog_basic", "pwm", "lowpass_12", .54,.002,.2,.6,.08,3,"pwm",.25,18,35,22),
    ("Trance", "sequence", "digital_fm", "analog_warm", "bandpass_12", .5,.001,.16,.45,.07,2,"sync",.14,32,30,20),
    ("Gate", "gate", "analog_warm", "pwm", "lowpass_12", .6,.006,.5,.85,.13,7,"bend",.03,10,33,40),
    ("Choir", "pad", "harmonic_smooth", "dying_sine", "lowpass_12", .55,.65,2,.85,1.3,5,"bend",.04,0,22,45),
    ("Dawn", "pad", "analog_warm", "pwm", "lowpass_12", .44,1.1,3,.95,1.8,8,"pwm",.1,0,28,50),
    ("Keys", "keys", "fm_piano", "harmonic_smooth", "lowpass_12", .6,.003,.8,.12,.35,1,"bend",.01,5,24,32),
    ("Atmos", "texture", "dying_sine", "digital_fm", "formant", .42,.8,2,.7,1.5,3,"fold",.08,10,35,50),
)
# Eight genuinely different articulations per recipe; audio screening selects
# a subset rather than promising that parameter differences imply diversity.
ART = ("Core", "Octave", "Short", "Wide", "Hollow", "Motion", "Edge", "Space")
COUNTS = {"lead":32,"acid":16,"bass":12,"midbass":12,"pluck":16,
          "sequence":12,"gate":8,"pad":8,"keys":6,"texture":6}
def clamp(x,a,b):
    return max(a,min(b,x))

def design(recipe, variant, seed, bpm):
    (name,role,t1,t2,flt,cut,attack,decay,sustain,release,voices,warp,amount,
     drive,echo,hall)=recipe
    rng=Random(f"{name}:{variant}:{seed}")
    mono=role in ("acid","bass","midbass")
    # Positions intentionally differ; only shipped Serum table aliases.
    pos=(64,96,32,64,128,48,160,80)[variant]
    osc=[dict(wavetable=t1,volume=.58,unison=voices,detune=.12 if voices>1 else 0.,
              table_position=pos,warp_mode=warp,warp_amount=amount,
              filter_routing="filter")]
    if t2:
        osc.append(dict(wavetable=t2,volume=.26,unison=1 if mono else 3,
                        octave=0,table_position=(32,64,96,128)[variant%4],
                        filter_routing="filter"))
    if variant==1 and len(osc)>1:
        osc[1]["octave"]=1
    if variant==2:
        decay*=.42
        sustain*=.35
        release*=.55
    if variant==3 and not mono:
        osc[0]["unison"]=min(16,voices+4)
        osc[0]["detune"]=.25
    if variant==4:
        flt="bandpass_12" if role not in ("bass","midbass") else "moog_lowpass_12"
        cut=clamp(cut+.09,.12,.8)
    if variant==6:
        osc[0]["warp_amount"]=clamp(amount+.16,0.,.65)
        drive=clamp(drive+20,0,90)
    if variant==7 and not mono:
        release*=1.7
        hall=min(55,hall+15)
        echo=min(48,echo+8)
    mods=[route("env1","filter0.cutoff",36 if role=="acid" else 20),
          route("macro0","filter0.cutoff",25),route("velocity","filter0.cutoff",10)]
    lfos=[]
    if role in ("gate","sequence","midbass") or variant==5:
        patterns=((0.,1.,.1,.8),(0.,.4,1.,.2),(1.,.1,.7,.0),(0.,1.,0.,.45))
        vals=patterns[variant%4]
        curve=[dict(x=0.,y=vals[0])]
        for k,v in enumerate(vals):
            curve.extend([dict(x=(k+.85)/4,y=v),
                          dict(x=(k+1)/4,y=vals[(k+1)%4])])
        lfos=[dict(mode="Retrig",beat_sync=True,rate=0.,curve=curve)]
        if role=="gate":
            mods.extend(route("lfo0",f"oscillator{k}.volume",-90)
                        for k in range(len(osc)))
        else:
            mods.append(route("lfo0","filter0.cutoff",28))
    chain=[]
    if drive:
        chain.append(fx("FXDistortion",100 if drive>45 else 38,
                        kParamMode=("kDiode1","kAsym","kOverdrive","kTapeSat")[variant%4],
                        kParamDrive=float(drive)))
        mods.append(route("macro1","fx0.wet",18))
    chain.append(fx("FXEQ",100,kParamFreq1=180. if not mono else 90.,
                    kParamGain1=-5. if not mono else -1.,
                    kParamFreq2=4500.,kParamGain2=3. if role=="lead" else 1.))
    chain.append(fx("FXComp",100,kParamRatio=2.8,kParamAttack=12.,
                    kParamRelease=180.,kParamThresh=.5,kParamMakeup=1.35))
    if echo:
        idx=len(chain)
        chain.append(fx("FXDelay",echo,kParamBeatSync=0.,
                        kParamTimeL=min(.34,30/bpm),kParamTimeR=min(.32,45/bpm),
                        kParamFeedback=36.+variant*2,kParamFreq=1400.+variant*130))
        mods.append(route("macro2",f"fx{idx}.wet",20))
    if hall:
        idx=len(chain)
        chain.append(fx("FXReverb",hall,kParamType="kHall" if variant%3 else "kVintage",
                        kParamSize=45.+variant*4,kParamDelay=35.+variant*5,
                        kParamWidth=85.))
        mods.append(route("macro3",f"fx{idx}.wet",18))
    if not mono:
        chain.append(fx("FXUtils",100,kParamHPF=100.,kParamWidth=90.))
    arp=None
    if role=="sequence":
        notes=(0,7,12,3,0,12,7,3) if variant%2 else (0,0,12,7,0,3,7,12)
        arp=dict(shape="pattern",rate=.5,gate=72.,pattern_step_beats=.25,
                 pattern_length_beats=2.,pattern=[dict(step=k,note_offset=n,
                 length_steps=.75) for k,n in enumerate(notes)])
    return PresetSpec.model_validate(dict(name=f"{role.upper()} - {name} {ART[variant]}",
        description=f"Factory wavetable trance {role}: {name} {ART[variant]}",
        oscillators=osc,filters=[dict(type=flt,cutoff=clamp(cut+rng.uniform(-.025,.025),0.,1.),
        resonance=58 if role=="acid" else 22,drive=22 if drive>45 else 7)],
        envelopes=[dict(attack=attack,decay=decay,sustain=sustain,release=release),
                   dict(attack=.001,decay=.16 if mono else .35,sustain=.05,release=.08)],
        lfos=lfos,mod_routes=mods,fx_chain=chain,arp=arp,
        macros=[dict(name=n,value=0.) for n in ("OPEN","BITE","ECHO","HALL")],
        **{"global":dict(mono=mono,poly_count=8,master_volume=.28,
                         portamento_time=.06 if role=="acid" else 0.)}))

def fingerprint(path):
    with wave.open(str(path),"rb") as f:
        sr=f.getframerate()
        ch=f.getnchannels()
        w=f.getsampwidth()
        raw=f.readframes(f.getnframes())
    if w==3:
        a=np.frombuffer(raw,np.uint8).reshape(-1,3).astype(np.int32)
        x=((a[:,0]|a[:,1]<<8|a[:,2]<<16)^0x800000)-0x800000
        x=x.astype(float)/8388608.
    elif w==2:
        x=np.frombuffer(raw,"<i2").astype(float)/32768.
    else:
        raise ValueError("Unsupported WAV")
    x=x.reshape(-1,ch)
    if not len(x) or np.max(np.abs(x))<.015 or np.max(np.abs(x))>=.999:
        raise ValueError("Silent, extremely quiet or clipped")
    # Stereo summed power rather than mono sum avoids hiding wide sounds.
    n=2048
    blocks=x[:len(x)//n*n].reshape(-1,n,ch)
    p=(np.abs(np.fft.rfft(blocks*np.hanning(n)[None,:,None],axis=1))**2).mean(axis=2)
    hz=np.fft.rfftfreq(n,1/sr)
    bands=np.geomspace(40,20000,33)
    spec=np.array([p[:,(hz>=a)&(hz<b)].mean(axis=0).sum()
                   for a,b in zip(bands,bands[1:])])
    spec=np.sqrt(spec/max(spec.sum(),1e-20))
    env=np.sqrt(np.mean(blocks**2,axis=(1,2)))
    env=np.interp(np.linspace(0,len(env)-1,48),np.arange(len(env)),env)
    env=env/max(np.linalg.norm(env),1e-12)
    return np.concatenate((spec*.8,env*.6))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",default="/Library/Audio/Presets/Xfer Records/Serum 2 Presets")
    p.add_argument("--renderer",default=str(Path.home()/"Documents/SynthLab/serum-render/.venv/bin/serum-render"))
    p.add_argument("--bpm",type=float,default=140.)
    p.add_argument("--seed",type=int,default=42)
    p.add_argument("--distance",type=float,default=.15)
    p.add_argument("--install-unreviewed", action="store_true", help="Install generated candidates without audio screening.")
    a=p.parse_args()
    root=Path(a.root)
    os.environ["SERUM_TABLES_PATH"]=str(root/"Tables")
    os.environ["SERUM_SAMPLES_PATH"]=str(root/"Samples")
    stage=Path(tempfile.mkdtemp(prefix="synthlab-factory-",dir=Path.home()/"Documents/SynthLab"))
    candidates=stage/"Candidates"
    candidates.mkdir()
    os.environ["SERUM_PRESETS_PATH"]=str(candidates)
    rows=[]
    for recipe in RECIPES:
        for variant in range(8):
            try:
                spec=design(recipe,variant,a.seed,a.bpm)
                result=generate_preset(spec)
                path=Path(result.splitlines()[0])
                rows.append((recipe[1],path))
            except Exception as e:
                print("Generation failed",recipe[0],variant,e)
    tests=root/"Presets"/"Test Banks"
    tests.mkdir(exist_ok=True)
    ids=[int(p.name.split(" - ")[0]) for p in tests.iterdir()
         if p.is_dir() and p.name.split(" - ")[0].isdigit()]
    bank=tests/f"{max(ids,default=0)+1:03d} - Factory Trance Lab"
    bank.mkdir()
    import shutil
    print("Generated", len(rows), "candidate files", flush=True)
    if not rows:
        bank.rmdir()
        raise SystemExit("No candidate presets generated. See generation errors above.")
    if a.install_unreviewed:
        total = 0
        for role, count in COUNTS.items():
            selected = [path for r, path in rows if r == role][:count]
            if not selected:
                continue
            target = bank / role
            target.mkdir()
            for path in selected:
                total += 1
                shutil.copy2(path, target / f"{total:03d} - {path.name}")
        print("Installed", total, "UNREVIEWED presets to", bank, flush=True)
        return
    report=[]
    total=0
    for role,count in COUNTS.items():
        role_dir=stage/role
        role_dir.mkdir()
        for r,path in rows:
            if r==role:
                shutil.copy2(path,role_dir/path.name)
        if not list(role_dir.glob("*.SerumPreset")):
            continue
        renders=stage/(role+"-renders")
        proc = subprocess.run([a.renderer,str(role_dir),str(renders),
            "--serum2","/Library/Audio/Plug-Ins/VST3/Serum2.vst3",
            "--note","48" if role in ("bass","midbass","acid") else "60",
            "--duration","4","--tail","2","--sample-rate","48000",
            "--bit-depth","24","--workers","2","--deterministic"],check=False)
        print("Renderer exit", proc.returncode, "WAV files", len(list(renders.rglob("*.wav"))), flush=True)
        accepted=[]
        for path in sorted(role_dir.glob("*.SerumPreset")):
            # renderer uses filename-safe stems; normalize both sides.
            def key(s):
                return "".join(c.lower() for c in s if c.isalnum())
            matches=[w for w in renders.rglob("*.wav") if key(w.stem)==key(path.stem)]
            if not matches:
                report.append(dict(name=path.name,status="render missing"))
                continue
            try:
                v=fingerprint(matches[0])
                d=min((float(np.linalg.norm(v-u)) for u in accepted),default=1.)
                if d<a.distance:
                    report.append(dict(name=path.name,status="similar",distance=d))
                    continue
                if len(accepted)>=count:
                    break
                total+=1
                target=bank/role
                target.mkdir(exist_ok=True)
                shutil.copy2(path,target/f"{total:03d} - {path.name}")
                accepted.append(v)
                report.append(dict(name=path.name,status="accepted",distance=d))
            except Exception as e:
                report.append(dict(name=path.name,status=str(e)))
        print(role,len(accepted),"of",count)
    (stage/"report.json").write_text(json.dumps(report,indent=2))
    print("Installed",total,"of",sum(COUNTS.values()),"to",bank)
    print("All renders and report:",stage)

if __name__=="__main__":
    main()
