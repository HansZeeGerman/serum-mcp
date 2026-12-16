"""Local, read-only reference corpus analysis. No network or preset modification."""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from serum_mcp.preset.introspect import extract_spec
from serum_mcp.preset.packer import unpack_file

ROLE_NAMES = {
    "ac": "acid", "acid": "acid", "gt": "gate", "gate": "gate",
    "gated": "gate", "ba": "bass", "bass": "bass", "ld": "lead",
    "lead": "lead", "pl": "pluck", "pluck": "pluck", "pd": "pad",
    "pad": "pad", "st": "stab", "stab": "stab", "arp": "sequence",
    "seq": "sequence", "chord": "chord", "ch": "chord", "fx": "fx",
}


def classify(name):
    words = re.findall(r"[a-z]+", name.lower())
    for word in ("acid", "gate", "gated"):
        if word in words:
            return ROLE_NAMES[word]
    return next((ROLE_NAMES[w] for w in words if w in ROLE_NAMES), "unknown")


def summarize(rows):
    cats = defaultdict(Counter)
    nums = defaultdict(list)
    for row in rows:
        spec = row["spec"]
        for osc in spec.get("oscillators", []):
            if osc["enabled"]:
                cats["wavetable"][osc["wavetable"]] += 1
                cats["warp"][osc["warp_mode"]] += 1
                for key in ("unison", "detune", "table_position", "volume", "warp_amount"):
                    nums["osc." + key].append(osc[key])
        for flt in spec.get("filters", []):
            if flt["enabled"]:
                cats["filter"][flt["type"]] += 1
                for key in ("cutoff", "resonance", "drive"):
                    nums["filter." + key].append(flt[key])
        envs = spec.get("envelopes", [])
        if envs:
            for key in ("attack", "decay", "sustain", "release"):
                nums["amp." + key].append(envs[0][key])
        chain = spec.get("fx_chain", [])
        cats["fx_order"][" > ".join(f["type"] for f in chain) or "dry"] += 1
        for unit in chain:
            cats["fx"][unit["type"]] += 1
            nums[unit["type"] + ".wet"].append(unit["wet"])
            for key, value in unit["params"].items():
                if isinstance(value, (float, int)) and not isinstance(value, bool):
                    nums[unit["type"] + "." + key].append(value)
                elif isinstance(value, str):
                    cats[unit["type"] + "." + key][value] += 1
        for route in spec.get("mod_routes", []):
            cats["mod_route"][route["source"] + " -> " + route["destination"]] += 1
        nums["mod_count"].append(len(spec.get("mod_routes", [])))
        nums["fx_count"].append(len(chain))
    return {
        "count": len(rows),
        "categorical": {k: dict(v.most_common(30)) for k, v in cats.items()},
        "numeric": {k: {"median": median(v), "min": min(v), "max": max(v),
                        "n": len(v)} for k, v in nums.items() if v},
    }


def scan(root):
    root = Path(root).expanduser().resolve(strict=True)
    rows, errors, seen = [], [], set()
    legacy = 0
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix.lower() == ".fxp":
            legacy += 1
        if path.suffix.lower() != ".serumpreset":
            continue
        if any(part.lower().startswith(("r2r-uplifting-", "synthlab-"))
               for part in path.relative_to(root).parts):
            continue
        try:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest in seen:
                continue
            preset = unpack_file(path)
            spec = extract_spec(preset.data).model_dump(mode="json", by_alias=True)
            name = str(preset.metadata.get("presetName") or path.stem)
            rows.append({"name": name, "path": str(path.relative_to(root)),
                         "role": classify(name + " " + str(path.parent.name)),
                         "sha256": digest, "spec": spec})
            seen.add(digest)
        except Exception as exc:
            errors.append({"path": str(path.relative_to(root)), "error": str(exc)})
    groups = defaultdict(list)
    for row in rows:
        groups[row["role"]].append(row)
    return {"schema": 1, "root": str(root), "count": len(rows),
            "legacy_fxp_skipped": legacy, "errors": errors,
            "profiles": {role: summarize(group) for role, group in groups.items()},
            "presets": rows}


def write_corpus(root, output):
    data = scan(root)
    output = Path(output).expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(data, indent=2, allow_nan=False))
    summary = {k: v for k, v in data.items() if k not in ("presets", "root")}
    output.with_name(output.stem + "-summary.json").write_text(
        json.dumps(summary, indent=2, allow_nan=False))
    return {"count": data["count"], "legacy_skipped": data["legacy_fxp_skipped"],
            "errors": len(data["errors"]),
            "roles": {k: v["count"] for k, v in data["profiles"].items()},
            "output": str(output)}
