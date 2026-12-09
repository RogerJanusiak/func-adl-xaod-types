"""Check an installed wheel against a known jet momentum using the released backend."""
import ast
import asyncio
import hashlib
import math
import sys
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

import uproot
from func_adl_xAOD.atlas.xaod.local_dataset import xAODDataset


FIXTURES = (
    "https://raw.githubusercontent.com/iris-hep/func_adl_xAOD/"
    "6c4ad5a4a700324b4518d3e0037e7e69b82782cc/tests/atlas/"
)


R21_JETS = "xaod/jets_10_events.root"
R21_JETS_SHA256 = "c3cdf651900337532131bc5c9012bead5d4d550590c01bd52f0fd5749e4085a0"
PHYSLITE = "r22_xaod/100events_ttbar.FullSim.DAOD_PHYSLITE-22.2.110.pool.root"
PHYSLITE_SHA256 = "ade1f44f8cf8296174cabc9bdb8a503fb844d8b8ec6a6fcc8f95be5c6c115e7d"


def fetch_fixture(directory: Path, fixture: str, digest: str) -> Path:
    # Mount only the public fixture. AnalysisBase reads it as its own user.
    input_dir = directory / "data"
    input_dir.mkdir()
    input_dir.chmod(0o755)
    source = input_dir / "input.root"
    with urlopen(FIXTURES + fixture, timeout=120) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Unexpected contents for {fixture}")
    source.write_bytes(data)
    source.chmod(0o644)
    return source


def check(release: str, directory: Path) -> None:
    series = release.split(".")[0]
    if series not in {"21", "22", "25"}:
        raise ValueError(f"No reference query for AnalysisBase {release}")
    types = import_module(f"func_adl_servicex_xaodr{series}")
    package_dir = Path(types.__file__).parent
    for source in package_dir.rglob("*.py"):
        # Older models store calibration Jinja templates with a .py suffix.
        if "templates" not in source.relative_to(package_dir).parts:
            compile(source.read_bytes(), str(source), "exec")
    events = types.FuncADLQuery()
    # Construct a calibrated query to exercise the installed Jinja resources.
    calibrated = events.SelectMany(lambda e: e.Jets(calibrate=True))
    if not any(isinstance(node, ast.Constant) and node.value == "add_job_script"
               for node in ast.walk(calibrated.query_ast)):
        raise AssertionError(f"{release}: calibrated jets produced no job script")
    if series == "21":
        fixture = R21_JETS
        digest = R21_JETS_SHA256
        expected = 52.02462890625
        jets = events.SelectMany(lambda e: e.Jets("AntiKt4EMTopoJets", False))
    else:
        fixture = PHYSLITE
        digest = PHYSLITE_SHA256
        expected = 94.9130625
        jets = events.SelectMany(lambda e: e.Jets("AnalysisJets", False))

    source = fetch_fixture(directory, fixture, digest)
    query = jets.Select(lambda jet: jet.pt() / 1000.0).AsROOTTTree(
        "result.root", "jets", ["pt"]
    )
    runner = xAODDataset(
        source,
        docker_image="gitlab-registry.cern.ch/atlas/athena/analysisbase",
        docker_tag=release,
        output_directory=directory,
    )
    result, = asyncio.run(runner.execute_result_async(query.query_ast, "Jet momentum"))
    with uproot.open(result) as output:
        actual = float(output["jets"]["pt"].array(library="np")[0])
    if not math.isclose(actual, expected, rel_tol=0, abs_tol=0.001):
        raise AssertionError(f"{release}: expected {expected} GeV, got {actual} GeV")
    print(f"{release}: first jet has pT {actual:.6f} GeV")


if __name__ == "__main__":
    with TemporaryDirectory() as scratch:
        check(sys.argv[1], Path(scratch))
