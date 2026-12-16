"""Second-generation original designs with bounded reference-derived priors."""
from __future__ import annotations

import random

from serum_mcp.generation.epic_leads import epic_lead
from serum_mcp.generation.flavour import make_spec, route
from serum_mcp.generation.spec import PresetSpec

ARCHITECTURES = {
    "acid": ("ladder", "pulse", "sync", "octave", "squelch", "metal"),
    "gate": ("wide", "pulse", "glass", "choir", "octave", "formant"),
    "bass": ("rolling", "reese", "pulse", "fm"),
    "lead": ("stack", "sync", "octave", "glass"),
    "pluck": ("glass", "pulse", "fm", "analog"),
    "pad": ("choir", "glass", "wide", "pulse"),
    "stab": ("metal", "sync", "octave", "pulse"),
}
GROOVES = (
    (1, 0, .85, 0, 1, .35, 0, .75, 1, 0, .65, .9, 0, .85, 0, .45),
    (1, .8, 0, .5, 0, 1, 0, .85, 1, 0, .65, 0, .8, .45, 0, 1),
    (0, .4, .8, 1, 0, .7, 0, 1, 0, .45, .8, 0, 1, 0, .65, .9),
    (1, 0, 0, .75, 1, 0, .85, 0, .45, 1, 0, .75, 0, 1, .5, 0),
)


def gate_curve(values, width=.65):
    # Each cycle has a small attack and release; no duplicate x coordinates.
    pts = [{"x": 0., "y": 1.}]
    size = len(values)
    for i, v in enumerate(values):
        start = i / size
        pts.extend([
            {"x": start + .025 / size, "y": 1. - v},
            {"x": start + width / size, "y": 1. - v},
            {"x": start + min(width + .10, .95) / size, "y": 1.},
            {"x": (i + 1) / size, "y": 1.},
        ])
    return pts


def design(flavour, role, index, bpm, seed, profiles=None):
    if role == "lead" and flavour == "uplifting":
        return epic_lead(index, bpm, seed, profiles)
    rng = random.Random(f"v2:{seed}:{role}:{index}")
    spec = make_spec(flavour, role, index, bpm, seed).model_dump(by_alias=True)
    arch = ARCHITECTURES[role][index % len(ARCHITECTURES[role])]
    osc = spec["oscillators"]
    filt = spec["filters"][0]
    env = spec["envelopes"]
    mods = spec["mod_routes"]
    fx = spec["fx_chain"]
    global_ = spec["global"]
    # Use diverse table positions, not just the first frame of each table.
    osc[0]["table_position"] = (40., 95., 150., 210., 65., 180.)[index % 6]
    if role == "acid":
        osc[0]["wavetable"] = ("acid", "analog_basic", "analog_mini",
                               "analog_warm", "pwm", "digital_fm")[index % 6]
        osc[0]["warp_mode"] = ("bend", "pwm", "sync", "bend", "soft_clip", "fold")[index % 6]
        osc[0]["warp_amount"] = (.08, .25, .30, .12, .18, .16)[index % 6]
        filt["cutoff"] = .30 + rng.uniform(-.06, .10)
        filt["resonance"] = (58, 68, 52, 46, 74, 57)[index % 6]
        env[0].update(decay=.24, sustain=.28, release=.065)
        env[1].update(decay=.12 + .045 * (index % 6), sustain=0., decay_curve=80.)
        global_.update(master_volume=.48, portamento_time=.10)
        mods.extend([route("velocity", "filter0.drive", 15),
                     route("velocity", "env1.decay", 12),
                     route("macro4", "oscillator0.warp_amount", 20),
                     route("macro5", "env1.decay", 24)])
        if arch == "octave":
            osc.append(dict(wavetable="analog_mini", octave=-1, volume=.18,
                            filter_routing="filter", unison=1))
    elif role == "gate":
        osc[0].update(unison=7, detune=.12 + rng.uniform(0, .06))
        osc[1].update(table_position=90., fine=-5., volume=.32, unison=5)
        if arch in ("choir", "octave", "wide"):
            osc.append(dict(wavetable="harmonic_smooth", octave=1, volume=.17,
                            unison=3, detune=.09, filter_routing="filter"))
        pattern = GROOVES[index % len(GROOVES)]
        # Quarter-note raw sync is known; full-bar rate is not calibrated yet.
        # Use 4-step sections until the full-bar timing probe is approved.
        phase = (index // len(GROOVES)) % 4
        segment = pattern[phase * 4:phase * 4 + 4]
        spec["lfos"][0]["curve"] = gate_curve(segment, (.48, .66, .82)[index % 3])
        spec["lfos"].append(dict(mode="Free", beat_sync=False, rate=.23,
                                 curve=[dict(x=0., y=0.), dict(x=.5, y=1.), dict(x=1., y=0.)]))
        mods = [m for m in mods if not m["source"].startswith("lfo0")]
        mods.extend(route("lfo0", f"oscillator{n}.volume", -100) for n in range(len(osc)))
        mods.extend([route("lfo1", "filter0.cutoff", 13),
                     route("lfo1", "oscillator1.table_position", 20),
                     route("macro4", "env0.release", 20),
                     route("macro5", "oscillator1.volume", 22)])
        global_["master_volume"] = .42
    else:
        osc[0]["warp_mode"] = "sync" if arch == "sync" else "bend"
        osc[0]["warp_amount"] = .10 + rng.uniform(0, .14)
        mods.extend([route("macro4", "oscillator0.warp_amount", 22),
                     route("macro5", "env0.release", 20)])
        global_["master_volume"] = .42
    spec["mod_routes"] = mods
    spec["macros"].extend([dict(name="CHARACTER", value=0), dict(name="SHAPE", value=0)])
    # Reference statistics inform bounded continuous settings, not copied patches.
    profile = (profiles or {}).get(role, {})
    numeric = profile.get("numeric", {})
    for field in ("resonance", "drive"):
        stat = numeric.get("filter." + field, {})
        if stat.get("n", 0) >= 5:
            filt[field] = max(0., min(100., .7 * filt[field] + .3 * stat["median"]))
    for unit in fx:
        stat = numeric.get(unit["type"] + ".wet", {})
        if unit["type"] != "FXEQ" and stat.get("n", 0) >= 5:
            unit["wet"] = max(0., min(100., .7 * unit["wet"] + .3 * stat["median"]))
        if unit["type"] == "FXDistortion":
            unit["params"]["kParamMode"] = ("kDiode1", "kTapeSat", "kOverdrive",
                                           "kAsym", "kSoftSat", "kSinFold")[index % 6]
        if unit["type"] == "FXDelay":
            unit["params"]["kParamBeatSync"] = 0.
        if unit["type"] == "FXReverb":
            unit["params"]["kParamType"] = "kHall" if role == "gate" else "kVintage"
    # V3: shape processing for the musical role, with separate topology
    # variations. Preserve modulation addressing when rearranging inserts.
    def bounded(value, low, high):
        return max(low, min(high, value))

    def prior(unit, param, default, low, high):
        stat = numeric.get(unit + "." + param, {})
        v = stat.get("median", default) if stat.get("n", 0) >= 5 else default
        return bounded(v, low, high)

    if role == "acid":
        filt["type"] = ("LadderAcid", "moog_lowpass_12", "bandpass_12",
                        "LadderAcid", "moog_lowpass_24", "moog_lowpass_12")[index % 6]
        filt["cutoff"] = bounded(.65 * filt["cutoff"] + .35 *
                                 prior("filter", "cutoff", .16, 0., .5), .07, .40)
        # Separate rhythmic amplitude articulation from resonant tone motion.
        if index % 3 == 0:
            spec["lfos"].append(dict(mode="Retrig", beat_sync=True, rate=0.,
                                     curve=gate_curve((1., .45, .85, 0.), .70)))
            mods.extend(route("lfo1", f"oscillator{n}.volume", -80)
                        for n in range(len(osc)))
        global_["master_volume"] = .30
    elif role in ("lead", "gate"):
        filt["cutoff"] = bounded(filt["cutoff"] + .12, .35, .85)
        osc[0]["wavetable"] = "default"
        osc[0]["table_position"] = 64.
        osc[0]["unison"] = 7
        osc[0]["detune"] = .13
        if len(osc) > 1:
            osc[1]["fine"] = 3.
    elif role == "pluck":
        filt["cutoff"] = bounded(filt["cutoff"] + .10, .30, .80)
        env[0].update(decay=.22, sustain=.0, release=.18)
        global_["master_volume"] = .50

    for unit in fx:
        kind, p = unit["type"], unit["params"]
        if kind == "FXDistortion" and role == "acid":
            p["kParamMode"] = ("kDiode1", "kDiode2", "kAsym",
                               "kOverdrive", "kSoftClip", "kDiode2")[index % 6]
            p["kParamDrive"] = prior(kind, "kParamDrive", 68., 45., 88.)
            unit["wet"] = (85., 100., 72.)[index % 3]
        if kind == "FXDelay":
            p["kParamFreq"] = prior(kind, "kParamFreq", 1700., 700., 3500.)
            p["kParamFeedback"] = prior(kind, "kParamFeedback", 38., 20., 58.)
            unit["wet"] = prior(kind, "wet", 27., 12., 42.)
        if kind == "FXReverb":
            p["kParamType"] = "kHall" if index % 3 else "kVintage"
            p["kParamSize"] = prior(kind, "kParamSize", 55., 30., 75.)
            p["kParamDelay"] = prior(kind, "kParamDelay", 38., 10., 90.)
            unit["wet"] = prior(kind, "wet", 25., 10., 48.)
        if kind == "FXEQ" and role != "bass":
            p["kParamFreq1"] = prior(kind, "kParamFreq1", 160., 90., 300.)
            p["kParamGain1"] = prior(kind, "kParamGain1", -7., -12., -2.)
            p["kParamFreq2"] = prior(kind, "kParamFreq2", 3800., 1600., 8500.)
            p["kParamGain2"] = prior(kind, "kParamGain2", 3., 0., 6.)
        if kind == "FXComp":
            p["kParamRatio"] = prior(kind, "kParamRatio", 2.5, 1.5, 5.)
            p["kParamMakeup"] = prior(kind, "kParamMakeup", 1.4, 1., 2.)
            p["kParamRelease"] = prior(kind, "kParamRelease", 140., 70., 300.)
            unit["wet"] = 85.

    # Some architectures compress before saturation; others after ambience.
    # Re-index existing FX modulation targets to match the new order.
    order = list(range(len(fx)))
    comp = next((i for i, u in enumerate(fx) if u["type"] == "FXComp"), None)
    if comp is not None and role == "acid":
        order.remove(comp)
        if index % 3 == 0:
            order.insert(0, comp)
        elif index % 3 == 1:
            order.append(comp)
        else:
            order.insert(min(2, len(order)), comp)
    lookup = {old: new for new, old in enumerate(order)}
    for m in mods:
        d = m["destination"]
        if d.startswith("fx") and "." in d:
            head, suffix = d.split(".", 1)
            if head[2:].isdigit():
                m["destination"] = f"fx{lookup[int(head[2:])]}.{suffix}"
    spec["fx_chain"] = [fx[i] for i in order]
    # Utility at end: no unsupported low-frequency-mono toggle asserted.
    if role in ("lead", "gate", "pluck", "pad"):
        spec["fx_chain"].append(dict(type="FXUtils", wet=100., params={
            "kParamWidth": 80. if role == "pluck" else 92.,
            "kParamHPF": 110. if role != "pad" else 75.,
        }))
    spec["name"] = f"{spec['name'].split(' - ')[0]} - SL3 {arch.title()} {index+1:03d}"
    spec["description"] = f"{flavour} {arch} {role}; experimental original design at {bpm:g} BPM."
    return PresetSpec.model_validate(spec)
