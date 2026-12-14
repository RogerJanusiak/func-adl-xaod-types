import awkward as ak
import numpy as np

import pytest
import uproot
from func_adl_type_generator import query as reference
from func_adl_xAOD.atlas.xaod.executor import atlas_xaod_executor


def test_reference_jet(release, tmp_path):
    reference.check(release, tmp_path)


def render_job(query, directory):
    backend = atlas_xaod_executor()
    try:
        tree = backend.apply_ast_transformations(query.query_ast)
        backend.write_cpp_files(tree, directory)
        return (directory / "query.cxx").read_text(), (
            directory / "ATestRun_eljob.py"
        ).read_text()
    finally:
        backend.reset()


@pytest.mark.parametrize("systematic", ["NOSYS", "JET_GroupedNP_1__1up"])
def test_calibrated_jet_job(types, release, tmp_path, systematic):
    tools = types.calibration_support.calib_tools
    events = tools.query_update(types.FuncADLQuery(), perform_overlap_removal=False)
    events = tools.query_sys_error(events, systematic)
    jets = events.SelectMany(lambda e: e.Jets(calibrate=True))
    result = jets.Select(lambda j: j.pt()).AsROOTTTree("jets.root", "jets", ["pt"])
    cpp, job = render_job(result, tmp_path)
    bank = tools.query_get(events).jet_collection
    separator = "_" if release.startswith("25.") else ""
    assert f"{bank}{separator}Calib_{systematic}" in cpp
    assert bank in job and systematic in job
    assert job.index(
        "calibrationAlgSeq =" if not separator else "config = TextConfig()"
    ) < job.index("addSelfToJob")
    compile(job, "ATestRun_eljob.py", "exec")


def test_uncalibrated_systematic_rejected(types):
    events = types.calibration_support.calib_tools.query_sys_error(
        types.FuncADLQuery(), "JET_GroupedNP_1__1up"
    )
    with pytest.raises(NotImplementedError, match="systematic error"):
        events.SelectMany(lambda e: e.Jets(calibrate=False))


def test_trigger_decision_and_matching_codegen(types, tmp_path):
    tdt_chain_fired = types.tdt_chain_fired
    tmt_match_object = types.tmt_match_object
    events = types.FuncADLQuery().Where(
        lambda e: tdt_chain_fired("HLT_mu26_ivarmedium")
    )
    muons = events.SelectMany(lambda e: e.Muons("Muons", False))
    matched = muons.Where(lambda mu: tmt_match_object("HLT_mu26_ivarmedium", mu, 0.1))
    result = matched.Select(lambda mu: mu.pt()).AsROOTTTree(
        "triggers.root", "muons", ["pt"]
    )
    cpp, _ = render_job(result, tmp_path)
    assert "m_trigDec->isPassed" in cpp
    assert "m_tmt->match" in cpp
    assert "TriggerMatchingToolLib" in (tmp_path / "package_CMakeLists.txt").read_text()


def test_selected_jets_match_input(types, release, xaod_input, execute_tree):
    cpp_float = types.cpp_float
    cpp_vfloat = types.cpp_vfloat
    cpp_vint = types.cpp_vint
    if release.startswith("21."):
        bank = "AntiKt4EMTopoJets"
        kinematics = "AntiKt4EMTopoJetsAux./AntiKt4EMTopoJetsAux."
        jets = types.FuncADLQuery().SelectMany(
            lambda e: e.Jets("AntiKt4EMTopoJets", False)
        )
    else:
        bank = "AnalysisJets"
        kinematics = "AnalysisJetsAuxDyn."
        events = types.FuncADLQueryPHYSLITE()
        jets = events.SelectMany(lambda e: e.Jets())
    if release.startswith("25."):
        # Run the R25 CP small-R jet sequence on already-calibrated PHYSLITE jets.
        # Pileup and overlap removal are separate corrections requiring other objects.
        events = types.calibration_support.calib_tools.query_update(
            events,
            perform_overlap_removal=False,
            correct_pileup=False,
            fix_daod_truth_record=False,
        )
        jets = events.SelectMany(lambda e: e.Jets(calibrate=True))
    result = jets.Where(lambda j: j.pt() > 30000).Select(
        lambda j: (
            j.pt() / 1000.0,
            j.eta(),
            j.getAttribute[cpp_float]("EMFrac"),
            j.getAttribute[cpp_vfloat]("EnergyPerSampling").Select(
                lambda energy: energy / 1000.0
            ),
            j.getAttribute[cpp_vint]("NumTrkPt500").Where(lambda n: n > 0),
        )
    )
    rows = execute_tree(result, ["pt", "eta", "emfrac", "sampling", "track_counts"])
    with uproot.open(xaod_input) as original:
        tree = original["CollectionTree"]
        pt = ak.flatten(tree[kinematics + "pt"].array()).to_numpy()
        eta = ak.flatten(tree[kinematics + "eta"].array()).to_numpy()
        emfrac = ak.flatten(tree[bank + "AuxDyn.EMFrac"].array()).to_numpy()
        mask = pt > 30000
        assert 0 < mask.sum() < len(pt)
        # Preserve one vector per selected jet, including the original sampling order.
        sampling = ak.flatten(tree[bank + "AuxDyn.EnergyPerSampling"].array(), axis=1)[
            mask
        ]
        counts = ak.flatten(tree[bank + "AuxDyn.NumTrkPt500"].array(), axis=1)[mask]
        counts = counts[counts > 0]
        assert ak.any(ak.num(counts) > 0)
        np.testing.assert_array_equal(ak.num(rows.track_counts), ak.num(counts))
        np.testing.assert_array_equal(ak.flatten(rows.track_counts), ak.flatten(counts))
        actual = rows.sampling
        np.testing.assert_array_equal(ak.num(actual), ak.num(sampling))
        assert ak.any(ak.num(sampling) > 1)
        np.testing.assert_allclose(
            ak.flatten(actual), ak.flatten(sampling) / 1000.0, rtol=1e-5
        )
        np.testing.assert_allclose(rows.emfrac, emfrac[mask], atol=1e-6)
        np.testing.assert_allclose(rows.pt, pt[mask] / 1000, rtol=1e-5)
        np.testing.assert_allclose(rows.eta, eta[mask], atol=1e-5)


@pytest.mark.parametrize(
    "collection,output_r25",
    [
        ("Electrons", "OutElectrons"),
        ("Photons", "OutPhotons"),
        ("Muons", "OutMuons"),
        ("TauJets", "OutTauJets"),
    ],
)
def test_overlap_collection_systematic(
    types, release, tmp_path, collection, output_r25
):
    systematic = "EG_SCALE_ALL__1up"
    events = types.calibration_support.calib_tools.query_sys_error(
        types.FuncADLQuery(), systematic
    )
    objects = events.SelectMany(f"lambda e: e.{collection}(calibrate=True)")
    result = objects.Select(lambda obj: obj.pt()).AsROOTTTree(
        "objects.root", "objects", ["pt"]
    )
    cpp, job = render_job(result, tmp_path)
    suffix = (
        f"{output_r25}_{systematic}"
        if release.startswith("25.")
        else f"_OR_{systematic}"
    )
    assert suffix + '"' in cpp
    assert systematic in job
    compile(job, "ATestRun_eljob.py", "exec")


def test_vector_attribute_availability(types, tmp_path):
    cpp_vint = types.cpp_vint
    cpp_vuint = types.cpp_vuint
    jets = types.FuncADLQuery().SelectMany(lambda e: e.Jets(calibrate=False))
    query = jets.Select(
        lambda jet: (
            jet.isAvailable[cpp_vint]("NumTrkPt500"),
            jet.isAvailable[cpp_vuint]("unsigned_counts"),
        )
    ).AsROOTTTree("availability.root", "jets", ["signed_counts", "unsigned_counts"])
    cpp, _ = render_job(query, tmp_path)
    assert cpp.count("bool isAvailable_") == 2
    assert 'isAvailable<std::vector<int>>("NumTrkPt500")' in cpp
    assert 'isAvailable<std::vector<unsigned int>>("unsigned_counts")' in cpp
