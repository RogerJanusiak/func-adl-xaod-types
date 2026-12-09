import importlib

import pytest


def pytest_addoption(parser):
    parser.addoption(
        "--atlas-release",
        required=True,
        help="AnalysisBase version matching the installed wheel",
    )


@pytest.fixture(scope="session")
def release(pytestconfig):
    return pytestconfig.getoption("--atlas-release")


@pytest.fixture(scope="session")
def types(release):
    series = release.split(".")[0]
    package = importlib.import_module(f"func_adl_servicex_xaodr{series}")
    assert package.atlas_release == release
    return package


@pytest.fixture(scope="session")
def xaod_input(release, tmp_path_factory):
    from func_adl_type_generator import query as reference

    directory = tmp_path_factory.mktemp("input")
    if release.startswith("21."):
        return reference.fetch_fixture(
            directory, reference.R21_JETS, reference.R21_JETS_SHA256
        )
    return reference.fetch_fixture(
        directory, reference.PHYSLITE, reference.PHYSLITE_SHA256
    )


@pytest.fixture
def execute_tree(xaod_input, release, tmp_path):
    """Run the generated query in its AnalysisBase container and read the output."""
    import asyncio
    import uproot
    from func_adl_xAOD.atlas.xaod.local_dataset import xAODDataset

    def execute(query, columns):
        from tempfile import mkdtemp
        from pathlib import Path

        output_directory = Path(mkdtemp(dir=tmp_path))
        result = query.AsROOTTTree("observed.root", "events", columns)
        dataset = xAODDataset(
            xaod_input,
            docker_image="gitlab-registry.cern.ch/atlas/athena/analysisbase",
            docker_tag=release,
            output_directory=output_directory,
        )
        (path,) = asyncio.run(
            dataset.execute_result_async(
                result.query_ast, "installed wheel integration"
            )
        )
        with uproot.open(path) as output:
            return output["events"].arrays(columns, library="ak")

    return execute
