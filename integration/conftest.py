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
