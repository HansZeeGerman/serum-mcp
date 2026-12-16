import json

import pytest

from serum_mcp.generation.flavour import PROFILES, flavour_bank, plan_bank


@pytest.mark.parametrize("flavour", list(PROFILES))
def test_bank_plan(flavour):
    roles = {"acid": 8, "gate": 6, "bass": 2, "lead": 2, "pluck": 2,
             "pad": 2, "stab": 2}
    specs = plan_bank(flavour, roles)
    assert len(specs) == 24
    assert len({s.name for s in specs}) == 24
    assert specs == plan_bank(flavour, roles)
    assert len({s.oscillators[0].wavetable for s in specs[:8]}) >= 4
    assert specs[0].arp is not None
    assert specs[3].arp is None
    for spec in specs:
        types = [unit.type for unit in spec.fx_chain]
        assert "FXEQ" in types
        assert "FXComp" in types
        if "FXReverb" in types:
            assert types.index("FXDelay") < types.index("FXReverb")
        for lfo in spec.lfos:
            if lfo.curve:
                xs = [p.x for p in lfo.curve]
                assert xs[0] == 0 and xs[-1] == 1
                assert all(a < b for a, b in zip(xs, xs[1:]))


def test_dry_run(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("dry run must not write")
    monkeypatch.setattr("serum_mcp.generation.flavour.generate_preset", forbidden)
    result = json.loads(flavour_bank("uplifting", {"acid": 3, "gate": 2}))
    assert result["status"] == "planned" and result["count"] == 5


@pytest.mark.parametrize("roles", [{}, {"unknown": 1}, {"acid": 201}, {"acid": 0}])
def test_invalid_role_counts(roles):
    with pytest.raises(ValueError):
        plan_bank("uplifting", roles)
