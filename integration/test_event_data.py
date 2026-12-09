"""Compare generated queries with the original xAOD, preserving event boundaries."""

import awkward as ak
import numpy as np
import pytest
import uproot


def event_branch(release, name):
    prefix = (
        "EventInfoAux./EventInfoAux."
        if release.startswith("21.")
        else "EventInfoAuxDyn."
    )
    return prefix + name


def test_event_identity_tracks_and_muons(types, release, xaod_input, execute_tree):
    # One output row per input event, including events with no selected muons.
    bank = "Muons" if release.startswith("21.") else "AnalysisMuons"
    events = types.FuncADLQuery()
    selected = events.Select(
        lambda e: (
            e.EventInfo("EventInfo").runNumber(),
            e.EventInfo("EventInfo").eventNumber(),
            e.TrackParticles("InDetTrackParticles").Count(),
            e.Muons(bank, False)
            .Where(lambda mu: mu.pt() > 7000)
            .Select(lambda mu: mu.pt() / 1000),
            e.Muons(bank, False)
            .Where(lambda mu: mu.pt() > 7000)
            .Select(lambda mu: mu.charge()),
        )
    )
    rows = execute_tree(selected, ["run", "event", "tracks", "muon_pt", "charge"])
    with uproot.open(xaod_input) as source:
        tree = source["CollectionTree"]
        for column, field in [("run", "runNumber"), ("event", "eventNumber")]:
            np.testing.assert_array_equal(
                rows[column], tree[event_branch(release, field)].array()
            )
        track_branch = next(
            k
            for k in tree.keys()
            if "InDetTrackParticlesAux" in k and k.endswith(".d0")
        )
        np.testing.assert_array_equal(rows.tracks, ak.num(tree[track_branch].array()))
        pt = tree[bank + "AuxDyn.pt"].array()
        charge = tree[bank + "AuxDyn.charge"].array()
        mask = pt > 7000
        counts = ak.num(pt[mask])
        assert ak.any(counts == 0) and ak.any(counts > 0)
        for field, expected in [("muon_pt", pt[mask] / 1000), ("charge", charge[mask])]:
            np.testing.assert_array_equal(ak.num(rows[field]), counts)
            np.testing.assert_allclose(
                ak.flatten(rows[field]), ak.flatten(expected), rtol=1e-5
            )


def test_calibrated_muon_collection(types, release, xaod_input, execute_tree):
    """Run the actual muon CP sequence and check output against its input event."""
    r21 = release.startswith("21.")
    bank = "Muons" if r21 else "AnalysisMuons"
    events = types.FuncADLQuery() if r21 else types.FuncADLQueryPHYSLITE()
    events = types.calibration_support.calib_tools.query_update(
        events,
        perform_overlap_removal=False,
        # The R21 simulation needs PRW to decorate EventInfo.RandomRunNumber.
        correct_pileup=r21,
        fix_daod_truth_record=False,
    )

    def measure(stream):
        selected = stream.Select(
            lambda e: (
                e.EventInfo("EventInfo").eventNumber(),
                e.Muons(calibrate=True).Select(lambda m: m.charge()),
                e.Muons(calibrate=True).Select(lambda m: m.pt() / 1000),
            )
        )
        return execute_tree(selected, ["event", "charge", "pt"])

    rows = measure(events)
    with uproot.open(xaod_input) as source:
        tree = source["CollectionTree"]
        np.testing.assert_array_equal(
            rows.event, tree[event_branch(release, "eventNumber")].array()
        )
        raw_charge = tree[bank + "AuxDyn.charge"].array()
        raw_pt = tree[bank + "AuxDyn.pt"].array()
    np.testing.assert_array_equal(ak.num(rows.charge), ak.num(rows.pt))
    if r21:
        # None of the muons in this fixed jet sample pass the Medium CP selection.
        assert ak.sum(ak.num(raw_pt)) == 34
        np.testing.assert_array_equal(ak.num(rows.pt), np.zeros(len(raw_pt)))
    else:
        assert ak.sum(ak.num(rows.pt)) > 0
    # Calibration may thin or rescale muons. Charge and event membership are conserved.
    for charge in (-1, 1):
        assert ak.all(
            ak.sum(rows.charge == charge, axis=1)
            <= ak.sum(raw_charge == charge, axis=1)
        )
    assert ak.all(abs(rows.charge) == 1)
    assert ak.all(np.isfinite(rows.pt)) and ak.all(rows.pt > 0)
    if release.startswith("25."):
        # R25 explicitly disables momentum recalibration for already calibrated PHYSLITE.
        for before, after in zip(ak.to_list(raw_pt / 1000), ak.to_list(rows.pt)):
            assert all(np.isclose(p, before, rtol=1e-5).any() for p in after)
    if release.startswith("22."):
        # The R22 CP sequence recalibrates the input muons. Exercise the
        # scale variation in a separate job so nominal decorations cannot leak.
        varied = measure(
            types.calibration_support.calib_tools.query_sys_error(
                events, "MUON_SCALE__1up"
            )
        )
        np.testing.assert_array_equal(varied.event, rows.event)
        np.testing.assert_array_equal(ak.num(varied.pt), ak.num(rows.pt))
        np.testing.assert_array_equal(
            ak.flatten(varied.charge), ak.flatten(rows.charge)
        )
        assert ak.all(np.isfinite(varied.pt)) and ak.all(varied.pt > 0)
        assert ak.any(abs(varied.pt - rows.pt) > 1e-5)


def test_trigger_decisions_on_physlite(types, release, xaod_input, execute_tree):
    if release.startswith("21."):
        pytest.skip("The R21 jet fixture contains no xTrigDecision object")
    tdt_chain_fired = types.tdt_chain_fired
    result = types.FuncADLQueryPHYSLITE().Select(
        lambda e: (
            e.EventInfo("EventInfo").eventNumber(),
            tdt_chain_fired("HLT_.*"),
            tdt_chain_fired("HLT_mu26_ivarmedium"),
            tdt_chain_fired("HLT_nonexistent_xaod_ci_chain"),
        )
    )
    rows = execute_tree(result, ["event", "any_hlt", "mu26", "absent"])
    with uproot.open(xaod_input) as source:
        expected = source["CollectionTree"][
            event_branch(release, "eventNumber")
        ].array()
    np.testing.assert_array_equal(rows.event, expected)
    assert ak.any(rows.any_hlt)
    assert not ak.any(rows.absent)
    assert ak.all((rows.mu26 == 0) | (rows.any_hlt != 0))
