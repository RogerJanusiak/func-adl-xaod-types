from pathlib import Path
import pytest
from func_adl_servicex_type_generator.loader import load_yaml


FIXTURES = Path(__file__).resolve().parent / "fixtures"

def test_load_full_file():
    data = load_yaml(FIXTURES / "xaod_r21_1.yaml")

    collection_dict = {c.name: c for c in data.collections}
    classes_dict = {c.name: c for c in data.classes}

    assert "DiTauJets" in collection_dict
    assert "xAOD.Jet_v1" in classes_dict

    di_jets = collection_dict["DiTauJets"]
    jets_class = classes_dict["xAOD.Jet_v1"]
    btagging = classes_dict["xAOD.BTagging_v1"]
    truth = classes_dict["xAOD.TruthParticle_v1"]
    event_info = collection_dict["EventInfo"]
    element_link = classes_dict["ElementLink_DataVector_xAOD_BTagging_v1__"]

    assert di_jets.name == "DiTauJets"
    assert di_jets.collection_item_type == "xAOD.DiTauJet_v1"
    assert di_jets.collection_type == "Iterable[xAOD.DiTauJet_v1]"
    assert di_jets.collection_item_type_name == "DiTauJet_v1"
    assert di_jets.cpp_item_type == "xAOD::DiTauJet_v1"
    assert di_jets.cpp_collection_type == "DataVector<xAOD::DiTauJet_v1>"

    assert jets_class.name == "xAOD.Jet_v1"
    assert jets_class.library == "xAODJet"
    assert len(jets_class.methods) > 0
    pt_methods = [m for m in jets_class.methods if m.name == "pt"]
    assert len(pt_methods) == 1
    assert pt_methods[0].return_type == "double"
    assert len(pt_methods[0].arguments) == 0
    assert len(pt_methods[0].param_arguments) == 0

    attr_methods = [m for m in jets_class.methods if m.name == "getAttribute"]
    assert len(attr_methods) == 1
    assert attr_methods[0].return_type == "U"
    assert len(attr_methods[0].param_arguments) == 1
    assert attr_methods[0].param_arguments[0].arg_type == "cpp_type[U]"
    assert attr_methods[0].param_helper == "type_support.index_type_forwarder"

    calc_llr = [m for m in btagging.methods if m.name == "calcLLR"]
    assert len(calc_llr) == 1
    assert len(calc_llr[0].arguments) == 2
    assert calc_llr[0].arguments[0].arg_type == "float"
    assert btagging.library is None

    assert len(event_info.cpp_include_file) == 1
    assert event_info.link_libraries == ["xAODEventInfo"]

    decayVtx = [m for m in truth.methods if m.name == "decayVtx"]
    assert len(decayVtx) == 1
    assert decayVtx[0].return_type == "const xAOD::TruthVertex_v1*"

    assert len(element_link.behaviors) == 1
    assert element_link.behaviors[0] == "xAOD::BTagging_v1**"

    assert "sys_error_tool" in data.metadata
    m_sys = data.metadata["sys_error_tool"]
    assert isinstance(m_sys.data, list)

    assert len(data.files) > 0
    trigger_list = [f for f in data.files if f.file_name == "trigger.py"]
    assert len(trigger_list) == 1
    trigger = trigger_list[0]

    assert len(trigger.init_lines) == 2
    assert len(trigger.contents) > 0
    assert trigger.contents[0].startswith("#")


def test_load_container_types():
    data = load_yaml(FIXTURES / "xaod_r21_1.yaml")
    classes_dict = {c.name: c for c in data.classes}

    non_container = classes_dict["xAOD.Jet_v1"]
    container = classes_dict["xAOD.JetConstituentVector"]

    assert non_container.cpp_container_type is None
    assert non_container.python_container_type is None

    assert container.cpp_container_type == "xAOD::JetConstituent*"
    assert container.python_container_type == "xAOD.JetConstituent"


def test_load_with_enums():
    data = load_yaml(FIXTURES / "xaod_r21_small.yaml")
    classes_dict = {c.name: c for c in data.classes}

    assert "xAOD.CaloCluster_v1" in classes_dict

    calo_cluster = classes_dict["xAOD.CaloCluster_v1"]

    assert len(calo_cluster.enums) == 3

    enum = calo_cluster.enums[0]
    assert enum.name == "ClusterSize"
    assert len(enum.values) == 18
    assert "Topo_633" in [v.name for v in enum.values]
    assert 12 == [v.value for v in enum.values if v.name == "Topo_633"][0]


@pytest.mark.parametrize("yaml_file", sorted(FIXTURES.glob("*.yaml")))
def test_load_all_test_files(yaml_file):
    data = load_yaml(yaml_file)
    assert data is not None

    assert "xAOD.CaloCluster_v1" in {c.name for c in data.classes}
