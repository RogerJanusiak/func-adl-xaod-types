import asyncio
import awkward as ak
import numpy as np

import pytest
import uproot
from func_adl_type_generator import query as reference
from func_adl_xAOD.atlas.xaod.executor import atlas_xaod_executor
from func_adl_xAOD.atlas.xaod.local_dataset import xAODDataset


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


def test_physlite_calibrated_jets(types, release, tmp_path):
    if release.startswith("21."):
        pytest.skip("The PHYSLITE dataset configuration starts with R22")
    source = reference.fetch_fixture(
        tmp_path, reference.PHYSLITE, reference.PHYSLITE_SHA256
    )
    events = types.FuncADLQueryPHYSLITE()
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
    else:
        # On R22 PHYSLITE, the generated dataset selects the stored calibration.
        jets = events.SelectMany(lambda e: e.Jets())
    result = (
        jets.Where(lambda j: j.pt() > 30000)
        .Select(lambda j: (j.pt() / 1000.0, j.eta()))
        .AsROOTTTree("selected.root", "jets", ["pt", "eta"])
    )
    dataset = xAODDataset(
        source,
        docker_image="gitlab-registry.cern.ch/atlas/athena/analysisbase",
        docker_tag=release,
        output_directory=tmp_path,
    )
    (path,) = asyncio.run(
        dataset.execute_result_async(result.query_ast, "calibrated jet selection")
    )
    with uproot.open(source) as original, uproot.open(path) as transformed:
        tree = original["CollectionTree"]
        pt = ak.flatten(tree["AnalysisJetsAuxDyn.pt"].array()).to_numpy()
        eta = ak.flatten(tree["AnalysisJetsAuxDyn.eta"].array()).to_numpy()
        mask = pt > 30000
        assert 0 < mask.sum() < len(pt)
        np.testing.assert_allclose(
            transformed["jets/pt"].array(library="np"), pt[mask] / 1000, rtol=1e-5
        )
        np.testing.assert_allclose(
            transformed["jets/eta"].array(library="np"), eta[mask], atol=1e-5
        )
