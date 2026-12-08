import ast
import importlib.util
import io
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest


@pytest.fixture
def reference(monkeypatch):
    # The query script normally runs in a separate environment with ROOT I/O
    # and the xAOD backend installed. Supply just those interfaces here.
    uproot = MagicMock()
    backend = MagicMock()
    monkeypatch.setitem(sys.modules, "uproot", uproot)
    monkeypatch.setitem(sys.modules, "func_adl_xAOD.atlas.xaod.local_dataset", backend)
    spec = importlib.util.find_spec("func_adl_type_generator.query")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "series,collection,expected",
    [
        ("21", "AntiKt4EMTopoJets", 52.02462890625),
        ("22", "AnalysisJets", 94.9130625),
        ("25", "AnalysisJets", 94.9130625),
    ],
)
@pytest.mark.parametrize(
    "failure", [None, "checksum", "momentum", "calibration", "syntax"]
)
def test_reference_query(
    reference, tmp_path, mocker, series, collection, expected, failure
):
    package = tmp_path / "installed"
    package.mkdir()
    module = package / "__init__.py"
    module.write_text("invalid python!" if failure == "syntax" else "")
    templates = package / "templates"
    templates.mkdir()
    (templates / "old.py").write_text("{% jinja %}")
    stream = MagicMock()
    stream.query_ast = ast.Constant(
        "missing" if failure == "calibration" else "add_job_script"
    )
    jets = mocker.Mock(return_value=stream)
    stream.SelectMany.side_effect = lambda select: select(SimpleNamespace(Jets=jets))
    stream.Select.side_effect = lambda select: (
        stream if select(SimpleNamespace(pt=lambda: 2500)) == 2.5 else None
    )
    imported = mocker.patch.object(
        reference,
        "import_module",
        return_value=SimpleNamespace(
            __file__=str(module),
            FuncADLQuery=lambda: stream,
        ),
    )
    download = mocker.patch.object(
        reference, "urlopen", return_value=io.BytesIO(b"fixture")
    )
    if failure != "checksum":
        digest = (
            "c3cdf651900337532131bc5c9012bead5d4d550590c01bd52f0fd5749e4085a0"
            if series == "21"
            else "ade1f44f8cf8296174cabc9bdb8a503fb844d8b8ec6a6fcc8f95be5c6c115e7d"
        )
        reference.hashlib = mocker.Mock()
        reference.hashlib.sha256.return_value.hexdigest.return_value = digest
    runner = reference.xAODDataset.return_value
    runner.execute_result_async = AsyncMock(return_value=["output.root"])
    output = reference.uproot.open.return_value.__enter__.return_value
    output["jets"]["pt"].array.return_value = [0 if failure == "momentum" else expected]
    release = series + ".2.1"
    if failure:
        errors = {
            "checksum": (ValueError, "Unexpected contents"),
            "momentum": (AssertionError, "expected"),
            "calibration": (AssertionError, "no job script"),
            "syntax": (SyntaxError, "invalid syntax"),
        }
        exception, message = errors[failure]
        with pytest.raises(exception, match=message):
            reference.check(release, tmp_path)
        if failure != "momentum":
            runner.execute_result_async.assert_not_awaited()
        return

    reference.check(release, tmp_path)
    imported.assert_called_once_with(f"func_adl_servicex_xaodr{series}")
    assert jets.call_args_list == [
        mocker.call(calibrate=True),
        mocker.call(collection, False),
    ]
    assert (
        "jets_10_events" if series == "21" else "DAOD_PHYSLITE"
    ) in download.call_args.args[0]
    source = tmp_path / "data/input.root"
    assert source.read_bytes() == b"fixture"
    assert reference.xAODDataset.call_args.kwargs["docker_tag"] == release
    stream.AsROOTTTree.assert_called_once_with("result.root", "jets", ["pt"])
    runner.execute_result_async.assert_awaited_once_with(
        stream.AsROOTTTree.return_value.query_ast, "Jet momentum"
    )


def test_unknown_reference_series(reference, tmp_path):
    with pytest.raises(ValueError, match="No reference query"):
        reference.check("99.0.1", tmp_path)
