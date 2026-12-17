"""15 factory-only arp leads. Run with python -m serum_mcp.arp_lead_010."""
from pathlib import Path
import os
import tempfile
import shutil
from serum_mcp.generation.spec import PresetSpec
from serum_mcp.preset.schema import SIMPLE_WAVETABLES
from serum_mcp.tools.generate_preset import generate_preset
from serum_mcp.preset.packer import unpack_file

ROOT = Path("/Library/Audio/Presets/Xfer Records/Serum 2 Presets")
BANK = ROOT / "Presets/Test Banks/010 - Airborne Arp Leads"
TABLES = ROOT / "Tables"
# Oscillator recipes: factory table, position, voices, detune, level, octave, pan.
def osc(table, pos, voices, detune, level, octave=0, pan=0, warp=None):
    if table in SIMPLE_WAVETABLES:
        path = SIMPLE_WAVETABLES[table].relative_path
    else:
        path = table
    if not (TABLES / path).is_file():
        raise FileNotFoundError("Required factory wavetable missing: " + str(TABLES / path))
    a = dict(wavetable=table, table_position=pos, unison=voices, detune=detune,
             volume=level, octave=octave, pan=pan, filter_routing="filter")
    if warp:
        a.update(warp_mode=warp[0], warp_amount=warp[1])
    return a

def saw(pos, voices, detune, level, octave=0, pan=0):
    for file in ("S2 Tables/Analog/Saw Drift J8.wav", "S2 Tables/Analog/Saw Alice.wav",
                 "S2 Tables/Analog/SynStringSaw.wav"):
        if (TABLES / file).is_file():
            return osc(file,pos,voices,detune,level,octave,pan)
    return osc("analog_basic", 128, voices,detune,level,octave,pan)

def fx(kind, wet, **params):
    return dict(type=kind, wet=wet, params=params)

def recipes():
    # name, oscillator topology, filter type/cutoff/resonance/env amount,
    # attack/decay/sustain/release, delay mix/feedback, reverb kind/mix/size,
    # coloration, spectral EQ
    return [
      ("Airborne", [saw(26,7,.09,.70), osc("analog_warm",66,3,.06,.32,1)],
       "lowpass_12", .71, 13, 27, (.004,.29,.38,.39), (39,46), ("kHall",37,82), None, (320,-3,6800,3)),
      ("Crystal Needle", [osc("digital_fm",35,3,.035,.65), osc("harmonic_smooth",110,5,.09,.32,1)],
       "lowpass_24", .76, 15, 18, (.001,.19,.28,.31), (46,48), ("kSpace",39,83), None, (280,-4,8200,2)),
      ("Juno Orbit", [osc("pwm",96,5,.13,.72), saw(100,3,.045,.26,1)],
       "moog_lowpass_12", .68, 16, 27, (.009,.33,.46,.52), (42,47), ("kVintage",38,79), None, (240,-2,6900,4)),
      ("Solar Teeth", [saw(88,9,.17,.62), osc("analog_mini",100,3,.06,.38,0)],
       "moog_lowpass_24", .72, 21, 24, (.002,.25,.44,.36), (32,42), ("kHall",31,74), ("kSoftClip",22,30), (330,-3,7900,2)),
      ("Glass Horizon", [osc("fm_piano",100,3,.045,.65), osc("dying_sine",100,5,.07,.28,1)],
       "lowpass_12", .82, 9, 14, (.003,.41,.32,.58), (44,56), ("kSpace",45,88), None, (350,-4,6200,3)),
      ("Silver Pulse", [osc("analog_basic",205,5,.08,.72), osc("pwm",150,3,.07,.29,0)],
       "bandpass_12", .70, 14, 13, (.002,.28,.40,.42), (40,49), ("kHall",37,81), None, (260,-2,5800,3)),
      ("Jetstream", [saw(142,11,.19,.69), osc("harmonic_smooth",146,3,.09,.21,1)],
       "lowpass_12", .80, 10, 15, (.018,.46,.55,.68), (38,52), ("kSpace",43,91), None, (350,-4,8400,3)),
      ("Acid Halo", [osc("acid",115,3,.045,.61), saw(62,5,.11,.32,1)],
       "moog_lowpass_24", .60, 35, 34, (.001,.24,.30,.35), (40,48), ("kHall",38,80), ("kDiode1",28,25), (300,-3,6400,3)),
      ("Fluted Light", [osc("flute",145,3,.05,.61), osc("harmonic_smooth",72,5,.12,.36,0)],
       "lowpass_12", .80, 9, 12, (.026,.42,.62,.72), (35,47), ("kAbyss",43,85), None, (240,-3,6700,4)),
      ("Prismatic Sync", [osc("analog_mini",104,3,.06,.68,warp=("sync",.16)), saw(48,5,.12,.27,1)],
       "lowpass_24", .72, 18, 25, (.003,.33,.41,.45), (39,45), ("kVintage",34,77), ("kTapeSat",15,28), (310,-3,7100,2)),
      ("Moonlit Echo", [osc("dying_sine",150,5,.09,.65), osc("fm_piano",152,3,.025,.37,1)],
       "lowpass_12", .66, 12, 20, (.007,.36,.30,.61), (52,60), ("kSpace",45,93), None, (300,-4,5800,4)),
      ("Neon Ribbon", [osc("pwm",198,7,.12,.60), osc("digital_fm",90,3,.07,.33,1)],
       "lowpass_12", .73, 18, 24, (.004,.22,.44,.37), (39,48), ("kHall",36,80), ("kSoftSat",13,22), (290,-3,7600,3)),
      ("Vortex Bell", [osc("harmonic_smooth",195,3,.035,.65), osc("analog_basic",0,1,0,.29,1)],
       "bandpass_12", .67, 23, 17, (.001,.47,.23,.64), (47,57), ("kAbyss",42,86), None, (320,-4,6600,3)),
      ("Aurora Drive", [osc("analog_warm",125,7,.14,.67), osc("analog_mini",180,5,.09,.28,1)],
       "moog_lowpass_12", .69, 20, 29, (.008,.38,.50,.51), (36,44), ("kHall",33,84), ("kOverdrive",20,29), (340,-3,7800,3)),
      ("Cloudbreak", [saw(175,7,.14,.61), osc("flute",140,3,.065,.24,1), osc("fm_piano",38,1,0,.16,0)],
       "lowpass_12", .74, 11, 20, (.014,.48,.56,.77), (43,54), ("kSpace",46,95), None, (350,-4,7400,4)),
    ]

def create_spec(row):
    name, oscs, ft, cut, res, sweep, amp, delay, verb, color, eq = row
    attack, decay, sustain, release = amp
    dm, fb = delay
    kind, rm, size = verb
    f1, g1, f2, g2 = eq
    chain = []
    if color:
        mode, drive, wet = color
        chain.append(fx("FXDistortion",wet,kParamMode=mode,kParamDrive=drive))
    chain += [fx("FXEQ",100,kParamFreq1=f1,kParamGain1=g1,kParamReso1=35,
                  kParamFreq2=f2,kParamGain2=g2,kParamReso2=25),
              fx("FXComp",100,kParamThresh=.44,kParamRatio=2.6,kParamAttack=12,
                  kParamRelease=105,kParamMakeup=1.35)]
    chain += [fx("FXDelay",dm,kParamBeatSync=False,kParamLink=False,
                 kParamTimeL=.214,kParamTimeR=.320,kParamFeedback=fb,kParamFreq=6200),
              fx("FXReverb",rm,kParamType=kind,kParamSize=size,kParamDelay=27,kParamWidth=100)]
    mods = [dict(source="env1",destination="filter0.cutoff",amount=sweep),
            dict(source="velocity",destination="filter0.cutoff",amount=9),
            dict(source="macro0",destination="filter0.cutoff",amount=25),
            dict(source="macro1",destination="env0.release",amount=24),
            dict(source="macro2",destination=f"fx{len(chain)-2}.wet",amount=25),
            dict(source="macro3",destination=f"fx{len(chain)-1}.wet",amount=25)]
    return PresetSpec.model_validate(dict(
          name="ARP - "+name, description="Factory-only trance arp lead; playable from MIDI, 140 BPM stereo echoes and spacious reverb.",
          oscillators=oscs+[dict(enabled=False)]*(5-len(oscs)),
          filters=[dict(type=ft,cutoff=cut,resonance=res,drive=10,stereo=50,key_track=True),dict(enabled=False)],
          envelopes=[dict(attack=attack,decay=decay,sustain=sustain,release=release),
                     dict(attack=.002,decay=min(.35,decay*.8),sustain=.08,release=.28)],
          macros=[dict(name=n,value=0) for n in ("Bright","Length","Echo","Space")],
          fx_chain=chain, mod_routes=mods,
          **{"global":dict(master_volume=.35,mono=False,poly_count=12,limit_same_note_polyphony=True)}))

def main():
    if not (ROOT/"Presets").is_dir() or not TABLES.is_dir():
        raise SystemExit("Serum 2 library not found: "+str(ROOT))
    os.environ["SERUM_TABLES_PATH"]=str(TABLES)
    os.environ["SERUM_SAMPLES_PATH"]=str(ROOT/"Samples")
    all_specs=[create_spec(row) for row in recipes()]
    assert len(all_specs)==15 and len({s.name for s in all_specs})==15
    BANK.parent.mkdir(parents=True,exist_ok=True)
    if BANK.exists() and any(BANK.iterdir()):
        raise SystemExit("Bank already exists; rename it first to preserve your patches: "+str(BANK))
    # Stage elsewhere, verify each native binary can be unpacked, only then publish.
    with tempfile.TemporaryDirectory(prefix="arp-leads-") as temp:
        os.environ["SERUM_PRESETS_PATH"]=temp
        files=[]
        for spec in all_specs:
            result=generate_preset(spec)
            file=Path(result.splitlines()[0])
            if not file.is_file() or file.suffix!=".SerumPreset" or file.stat().st_size<100:
                raise RuntimeError("No valid native preset written: "+str(file))
            unpack_file(file)
            files.append(file)
            print("Verified", file.name)
        if len({f.name for f in files})!=15:
            raise RuntimeError("Preset filenames are not unique")
        BANK.mkdir(exist_ok=True)
        for f in files:
            shutil.copy2(f,BANK/f.name)
    installed=list(BANK.glob("*.SerumPreset"))
    if len(installed)!=15 or not all(f.stat().st_size>100 for f in installed):
        raise RuntimeError("Installation verification failed")
    print(f"Installed {len(installed)} of 15 native presets: {BANK}")

if __name__ == "__main__":
    main()
