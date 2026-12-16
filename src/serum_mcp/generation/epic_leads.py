"""Original euphoric leads, with distinct layer and production architectures."""
from __future__ import annotations

import random

from serum_mcp.generation.flavour import fx, route
from serum_mcp.generation.spec import PresetSpec

# Name, unison A/B/C, octave B/C, detune A/B/C, ambience wet levels.
VOICINGS = (
    ("Horizon", (9, 16, 3), (0, 1), (.24, .38, .08), (38, 36)),
    ("Ascension", (12, 7, 5), (0, 1), (.32, .17, .10), (44, 42)),
    ("Celestial", (7, 16, 7), (1, 0), (.19, .34, .14), (35, 40)),
    ("Anthem", (16, 8, 1), (0, 1), (.40, .25, 0.), (30, 28)),
    ("Elysium", (8, 12, 5), (0, 1), (.22, .30, .15), (42, 47)),
    ("Eternity", (9, 7, 16), (0, 1), (.29, .33, .27), (40, 34)),
    ("Radiance", (7, 9, 3), (1, 0), (.17, .25, .09), (32, 30)),
    ("Afterlight", (12, 5, 7), (0, 1), (.28, .12, .16), (45, 45)),
    ("Solstice", (16, 7, 1), (0, 0), (.35, .16, 0.), (34, 38)),
    ("Beyond", (8, 16, 10), (0, 1), (.26, .31, .21), (46, 40)),
    ("Halcyon", (9, 12, 3), (0, 1), (.20, .36, .06), (40, 48)),
    ("Immortal", (16, 9, 5), (0, 1), (.32, .24, .12), (36, 33)),
)


def epic_lead(index, bpm=140., seed=42, profiles=None):
    name, voices, octaves, detune, wet = VOICINGS[index % len(VOICINGS)]
    rng = random.Random(f"epic:{seed}:{index}")
    # Original additive saw/pulse frames avoid guessing factory frame indices.
    saw = [[1. / h for h in range(1, 65)]]
    pulse = [[(1. / h if h % 2 else .12 / h) for h in range(1, 65)]]
    bright = [[1. / h**.83 for h in range(1, 65)]]
    tables = (saw, bright, pulse)
    if index % 3 == 1:
        tables = (bright, saw, saw)
    if index % 3 == 2:
        tables = (saw, pulse, bright)
    osc = [
        dict(custom_harmonics=tables[i], volume=(.47, .36, .13)[i],
             octave=(0, *octaves)[i], fine=(0., -3., 4.)[i],
             unison=voices[i], detune=detune[i], filter_routing="filter")
        for i in range(3)
    ]
    # Keep the main note centered; width arises from unison, not hard panning.
    # Reference chains often use EQ, compression, filtered delay and hall.
    numeric = (profiles or {}).get("lead", {}).get("numeric", {})

    def ref(key, default, low, high):
        s = numeric.get(key, {})
        value = .75 * default + .25 * s["median"] if s.get("n", 0) >= 5 else default
        return max(low, min(high, value))

    chain = [
        fx("FXUtils", 100., kParamHPF=115. + (index % 3) * 20., kParamWidth=100.),
        fx("FXEQ", 100., kParamFreq1=180., kParamGain1=-6.,
           kParamFreq2=6200., kParamGain2=4. + index % 3),
    ]
    if index % 4 == 1:
        chain.append(fx("FXHyperD", 18., kParamDetune=12., kParamUnison=3.,
                        kParamDimESize=18., kParamDimEWet=22.))
    if index % 4 == 3:
        chain.append(fx("FXDistortion", 20., kParamMode="kTapeSat", kParamDrive=28.))
    chain.append(fx("FXComp", 100., kParamRatio=2.6, kParamAttack=12.,
                    kParamRelease=ref("FXComp.kParamRelease", 240., 100., 300.),
                    kParamThresh=.5, kParamMakeup=1.35))
    beat = 60. / bpm
    delay = len(chain)
    chain.append(fx("FXDelay", ref("FXDelay.wet", wet[0], 25., 48.),
                    kParamBeatSync=0., kParamTimeL=min(.34, beat*.5),
                    kParamTimeR=min(.32, beat*.75),
                    kParamFeedback=ref("FXDelay.kParamFeedback", 47., 35., 60.),
                    kParamFreq=ref("FXDelay.kParamFreq", 1550., 900., 2700.)))
    verb = len(chain)
    chain.append(fx("FXReverb", ref("FXReverb.wet", wet[1], 24., 48.),
                    kParamType="kVintage" if index % 4 == 2 else "kHall",
                    kParamSize=48. + (index % 4)*6.,
                    kParamDelay=55. + (index % 4)*8., kParamWidth=90.))
    chain.append(fx("FXEQ", 100., kParamFreq1=250., kParamGain1=-3.,
                    kParamFreq2=4200., kParamGain2=1.5))
    if index % 3 == 0:
        chain.append(fx("FXComp", 55., kParamRatio=2., kParamAttack=30.,
                        kParamRelease=300., kParamThresh=.6, kParamMakeup=1.))
    mods = [
        route("env1", "filter0.cutoff", 24.),
        route("macro0", "filter0.cutoff", 24.),
        route("mod_wheel", "filter0.cutoff", 20.),
        route("macro1", "oscillator2.volume", 20.),
        route("macro2", f"fx{delay}.wet", 15.),
        route("macro3", f"fx{verb}.wet", 18.),
        route("macro4", "env0.release", 18.),
        route("velocity", "filter0.cutoff", 8.),
    ]
    return PresetSpec.model_validate({
        "name": f"LD - {name} {index+1:03d}",
        "description": f"Epic uplifting lead; three original layers, {bpm:g} BPM delay.",
        "oscillators": osc,
        "filters": [dict(type="moog_lowpass_12", cutoff=.53+rng.uniform(-.04,.05),
                         resonance=12.+index%4*3., drive=10.)],
        "envelopes": [dict(attack=.006, decay=.65, sustain=.86, release=.20),
                      dict(attack=.003, decay=.38, sustain=.25, release=.18)],
        "macros": [dict(name=n,value=0.) for n in
                   ("OPEN","AIR","ECHO","HALL","RELEASE")],
        "mod_routes": mods, "fx_chain": chain,
        "global": dict(master_volume=.26, mono=False, poly_count=8,
                       limit_same_note_polyphony=True),
    })
