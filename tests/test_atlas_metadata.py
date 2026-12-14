import ast
import importlib
from pathlib import Path
import shutil

from func_adl import ObjectStream
from func_adl_types_atlas import build_xaod_edm
import pytest


@pytest.mark.parametrize("series", ["21", "22", "25"])
def test_series_calibration_scripts(tmp_path, monkeypatch, series):
    """Load the same common files and per-series overrides that enter the model."""
    source = Path(build_xaod_edm.__file__).parent / "native/metadata"
    package = tmp_path / f"metadata_r{series}"
    package.mkdir()
    (package / "__init__.py").touch()
    templates = package / "templates"
    templates.mkdir()
    for folder in (source, source / series):
        for path in folder.glob("*.py"):
            shutil.copy(path, package)
        for path in folder.glob("*.jinja"):
            shutil.copy(path, templates)
    monkeypatch.syspath_prepend(str(tmp_path))
    calibration = importlib.import_module(package.name + ".calibration_support")
    tools = calibration.calib_tools
    stream = ObjectStream(ast.Name(id="events", ctx=ast.Load()))
    default = tools.default_config()
    assert default.jet_collection == "AntiKt4EMPFlowJets"
    if series != "21":
        assert tools.default_config("PHYSLITE").jet_collection == "AnalysisJets"
    updated = tools.query_update(stream, jet_collection="CustomJets")
    assert tools.query_get(updated).jet_collection == "CustomJets"
    assert tools.query_get(stream) == default
    with pytest.raises(ValueError, match="Unknown calibration"):
        tools.query_update(stream, missing_option=True)

    def jets(args):
        return ast.parse(f"e.Jets({args})", mode="eval").body

    _, call = calibration.fixup_collection_call(
        updated, jets("calibrate=False"), "jet_collection"
    )
    assert ast.literal_eval(call.args[0]) == "CustomJets"
    calibrated, call = calibration.fixup_collection_call(
        stream, jets("calibrate=True"), "jet_collection"
    )
    assert ast.literal_eval(call.args[0])
    assert "add_job_script" in ast.dump(calibrated.query_ast)
    with pytest.raises(NotImplementedError, match="systematic error"):
        calibration.fixup_collection_call(
            tools.query_sys_error(stream, "JET_UP"),
            jets("calibrate=False"),
            "jet_collection",
        )
    with pytest.raises(TypeError, match="Unknown argument"):
        calibration.fixup_collection_call(stream, jets("other=True"), "jet_collection")


def test_trigger_and_typed_attribute_callbacks(mocker):
    from func_adl_types_atlas.native.metadata import trigger, type_support

    stream = mocker.Mock()
    stream.MetaData.return_value = stream
    call = ast.parse("jet.getAttribute('energy')", mode="eval").body
    for callback, name in [
        (trigger._tdt_chain_fired_processor, "tdt_chain_fired"),
        (trigger._tmt_match_object_processor, "tmt_match_object"),
    ]:
        stream.reset_mock()
        assert callback(stream, call) == (stream, call)
        records = [args.args[0] for args in stream.MetaData.call_args_list]
        assert records[0]["name"] == name
        assert any(
            "TrigDecisionToolLib" in r.get("link_libraries", []) for r in records
        )
    for typ in (type_support.cpp_int, type_support.cpp_vfloat):
        _, typed, python_type = type_support.cpp_generic_1arg_callback(
            "getAttribute", stream, call, typ
        )
        md = stream.MetaData.call_args.args[0]
        assert (
            typed.func.attr == md["name"] == "getAttribute_" + typ.actual_cpp_type_norm
        )
        assert md["return_is_collection"] == typ.is_collection
        assert python_type is (float if typ.is_collection else int)
        assert call.func.attr == "getAttribute"


@pytest.mark.parametrize(
    "name,cpp,python,vector",
    [
        ("cpp_uint", "unsigned int", int, False),
        ("cpp_vuint", "unsigned int", int, True),
        ("cpp_vdouble", "double", float, True),
        ("cpp_string", "std::string", str, False),
    ],
)
@pytest.mark.parametrize("method", ["getAttribute", "auxdataConst", "isAvailable"])
def test_typed_method_results(mocker, name, cpp, python, vector, method):
    from func_adl_types_atlas.native.metadata import type_support

    stream = mocker.Mock()
    call = ast.parse(f"obj.{method}('field')", mode="eval").body
    _, typed, result = type_support.cpp_generic_1arg_callback(
        method, stream, call, getattr(type_support, name)
    )
    metadata = stream.MetaData.call_args.args[0]
    argument = f"std::vector<{cpp}>" if vector else cpp
    assert f"->{method}<{argument}>" in metadata["code"][0]
    assert typed.func.attr == metadata["name"]
    assert typed.func.attr.isidentifier()
    predicate = method == "isAvailable"
    assert metadata["return_type"] == ("bool" if predicate else cpp)
    assert metadata["return_is_collection"] == (vector and not predicate)
    assert result is (bool if predicate else python)
