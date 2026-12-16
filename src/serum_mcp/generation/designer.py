"""Second-generation original designs with bounded reference-derived priors."""
from __future__ import annotations

import random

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
    spec["name"] = f"{spec['name'].split(' - ')[0]} - SL2 {arch.title()} {index+1:03d}"
    spec["description"] = f"{flavour} {arch} {role}; experimental original design at {bpm:g} BPM."
    return PresetSpec.model_validate(spec)
