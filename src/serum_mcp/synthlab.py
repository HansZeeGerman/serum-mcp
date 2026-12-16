"""Local CLI: corpus analysis, generation, real rendering, objective audio QA."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import wave
from pathlib import Path
from uuid import uuid4

import numpy as np

from serum_mcp.generation.designer import design
from serum_mcp.generation.flavour import PROFILES
from serum_mcp.generation.reference_corpus import write_corpus
from serum_mcp.tools.generate_preset import generate_preset


def audio_metrics(path):
    with wave.open(str(path), "rb") as f:
        sr, channels, width = f.getframerate(), f.getnchannels(), f.getsampwidth()
        raw = f.readframes(f.getnframes())
    if width == 3:
        a = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
        n = a[:, 0] | (a[:, 1] << 8) | (a[:, 2] << 16)
        x = ((n ^ 0x800000) - 0x800000) / 8388608.
    elif width == 2:
        x = np.frombuffer(raw, dtype="<i2").astype(float) / 32768.
    else:
        raise ValueError("Expected 16/24-bit PCM WAV")
    x = x.reshape(-1, channels)
    if not len(x):
        raise ValueError("Empty audio")
    peak = float(np.max(np.abs(x)))
    rms = float(np.sqrt(np.mean(x*x)))
    mono = x.mean(axis=1)
    active = x[:min(len(x), sr*8)]
    frame = min(4096, len(mono))
    if frame < 2:
        raise ValueError("Audio too short")
    spectra = []
    for start in range(0, min(len(mono), sr*8)-frame+1, frame):
        v = mono[start:start+frame] * np.hanning(frame)
        spectra.append(np.abs(np.fft.rfft(v))**2)
    power = np.mean(spectra, axis=0)
    freq = np.fft.rfftfreq(frame, 1/sr)
    total = max(float(power.sum()), 1e-20)
    corr = None
    if channels == 2 and np.std(x[:,0]) > 1e-9 and np.std(x[:,1]) > 1e-9:
        corr = float(np.corrcoef(x[:,0], x[:,1])[0,1])
    flags = []
    if peak < .001:
        flags.append("silent")
    elif peak < .063:
        flags.append("very_quiet")
    if peak >= .999:
        flags.append("sample_clipping")
    if corr is not None and corr < -.15:
        flags.append("mono_cancellation_risk")
    db = lambda v: 20 * np.log10(max(v, 1e-12))
    bands = [float(power[(freq>=lo)&(freq<hi)].sum()/total)
             for lo, hi in [(20,120),(120,300),(300,1000),(1000,3000),(3000,8000),(8000,24000)]]
    return {"peak_dbfs": float(db(peak)), "rms_dbfs": float(db(rms)),
            "active_rms_dbfs": float(db(np.sqrt(np.mean(active*active)))),
            "centroid_hz": float(np.dot(freq,power)/total),
            "band_energy": bands, "stereo_correlation": corr,
            "duration_seconds": len(x)/sr, "flags": flags}


def assess(root):
    root = Path(root)
    results = []
    for path in sorted(root.rglob("*.wav")):
        try:
            result = audio_metrics(path)
            result["file"] = str(path.relative_to(root))
            results.append(result)
        except Exception as exc:
            results.append({"file": str(path), "flags": ["read_error"], "error": str(exc)})
    report = {"count": len(results), "results": results,
              "warning": "Objective diagnostics only; musical quality and AU loading not certified."}
    (root/"qa.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    return report


def create(args):
    root = Path(args.output).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    bank = root / ("SynthLab-" + uuid4().hex[:10])
    bank.mkdir()
    os.environ["SERUM_PRESETS_PATH"] = str(bank)
    profiles = {}
    if args.profile:
        profiles = json.loads(Path(args.profile).expanduser().read_text())["profiles"]
    rows = []
    for item in args.roles.split(","):
        role, count = item.split(":")
        count = int(count)
        if not 1 <= count <= 50:
            raise ValueError("Each role count must be 1–50")
        for i in range(count):
            try:
                spec = design(args.flavour, role, i, args.bpm, args.seed, profiles)
                result = generate_preset(spec)
                rows.append({"role": role, "name": spec.name, "status": "written",
                             "path": result.splitlines()[0],
                             "spec": spec.model_dump(mode="json", by_alias=True)})
            except Exception as exc:
                rows.append({"role": role, "index": i, "status": "failed", "error": str(exc)})
    (bank/"manifest.json").write_text(json.dumps(rows, indent=2))
    paths = [x["path"] for x in rows if x["status"] == "written"]
    print(json.dumps({"bank": str(bank), "written": len(paths),
                      "failed": [x for x in rows if x["status"]=="failed"]}, indent=2))
    if args.renderer and paths:
        out = bank/"renders"
        cmd = [str(Path(args.renderer).expanduser()), str(bank), str(out),
               "--serum2", args.plugin, "--note", "48", "--velocity", "110",
               "--duration", "8", "--tail", "4", "--sample-rate", "48000",
               "--bit-depth", "24", "--workers", "2", "--deterministic", "--json"]
        proc = subprocess.run(cmd, check=False)
        if out.is_dir():
            print(json.dumps(assess(out), indent=2))
        if proc.returncode:
            raise SystemExit(proc.returncode)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan")
    s.add_argument("root")
    s.add_argument("output")
    a = sub.add_parser("qa")
    a.add_argument("root")
    g = sub.add_parser("generate")
    g.add_argument("--output", required=True)
    g.add_argument("--roles", default="acid:6,gate:6")
    g.add_argument("--flavour", choices=PROFILES, default="uplifting")
    g.add_argument("--bpm", type=float, default=140)
    g.add_argument("--seed", type=int, default=42)
    g.add_argument("--profile")
    g.add_argument("--renderer")
    g.add_argument("--plugin", default="/Library/Audio/Plug-Ins/VST3/Serum2.vst3")
    args = p.parse_args()
    if args.cmd == "scan":
        print(json.dumps(write_corpus(args.root, args.output), indent=2))
    elif args.cmd == "qa":
        print(json.dumps(assess(args.root), indent=2))
    else:
        if not 120 <= args.bpm <= 150:
            p.error("BPM must be between 120 and 150")
        create(args)


if __name__ == "__main__":
    main()
