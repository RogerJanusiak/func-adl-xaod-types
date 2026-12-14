# ATLAS xAOD type packages for func_adl

`func-adl-atlas-xaod-tooling` turns the C++ types in an ATLAS AnalysisBase release into a typed Python package for that series. The `xaod-types` command extracts a YAML model, builds the distribution, and checks the installed wheel by running a jet query with the [xAOD query backend](https://github.com/iris-hep/func_adl_xAOD).

## Develop locally

From the repository root, install the tooling with Python 3.10 or later and run the Python tests.

```bash
python -m pip install -e '.[dev]'
python -m pytest
```

For a full R22 build, start Docker and run the commands below. Extraction compiles the C++ code and runs CTest inside the matching AnalysisBase image before writing the YAML. The build step can also run independently from an existing YAML model.

```bash
xaod-types extract 22.2.113 model/types.yaml
xaod-types build model/types.yaml --version 0.1.0a1 --dist-dir dist/r22
xaod-types test 22.2.113 dist/r22/*.whl
```

The query check installs the wheel in a fresh environment, compiles the generated Python modules, constructs a calibrated jet query to exercise the templates, and runs an uncalibrated jet query against a reference momentum. To build under a personal PyPI distribution name, pass `--distribution-prefix rogerjanusiak-test-` to `build`. Use a separate environment for each test installation because it provides the same import name as the corresponding production package.

## Where to make changes

| To change | Go to |
| --- | --- |
| Which ATLAS classes, methods, and calibration metadata enter the YAML | [Extractor and C++ tests](src/atlas_type_extractor/native/) |
| How the YAML becomes Python code, package metadata, and user documentation | [Renderer and Jinja templates](src/python_package_generator/) |
| The CLI and the installed-wheel query | [Release commands](src/release_coordinator/) |
| Generator tests and sample YAML models | [Python tests](tests/) |
| Release selection, build order, or publication | [GitHub Actions](.github/workflows/) |

The source folders are named for their roles. The root `pyproject.toml` maps them to their historical Python import names for both editable installs and wheels.

The extractor follows types reachable from ATLAS collections. ROOT reflection limits which typedefs and template classes it can translate. The extractor reports omitted classes and methods on standard error. The Python renderer omits methods whose C++ names cannot be used as Python identifiers, such as `std::locale::global`.

For native development, open the repository root in the included VS Code dev container. In a terminal with the AnalysisBase environment active, build and test the extractor directly.

```bash
cd src/atlas_type_extractor/native
cmake -S . -B build
cmake --build build
(cd build && ctest --output-on-failure)
```

## Typed auxiliary data

Use the generated package’s `cpp_uint` for an unsigned C++ integer and `cpp_vuint` for a vector of unsigned integers. The type must match the stored decoration. For example, this query reads the object quality flags on PHYSLITE electrons that have the decoration.

```python
from func_adl_servicex_xaodr25 import FuncADLQuery, cpp_uint

electrons = FuncADLQuery().SelectMany(lambda e: e.Electrons("AnalysisElectrons", False))
quality = electrons.Where(lambda el: el.isAvailable[cpp_uint]("OQ")).Select(
    lambda el: el.auxdataConst[cpp_uint]("OQ")
)
```

`isAvailable` always returns a boolean, including when checking for a vector. Regenerate the YAML and rebuild the series wheel to pick up new type helpers. Existing YAML embeds the older helpers.

## Integration tests

The [integration suite](integration/) runs against a freshly installed series wheel. It exercises trigger decisions and muon matching through the C++ backend, renders nominal and systematic calibration jobs, and compares selected jets with the original ROOT branches. All three releases check per-jet calorimeter energies and track counts, displaced track selections, event identifiers and muon calibrations. R22 and R25 also compare selected electrons, photons and taus with PHYSLITE and check unsigned object quality flags and missing decorations. The R21 jet sample lacks these PHYSLITE collections and the trigger decision object.

To reproduce a CI integration job, start Docker and use a clean Python environment with the tooling and the matching generated wheel installed. From the checkout, run:

```bash
python -m pip install . dist/r22/*.whl 'func-adl-xAOD[local]' uproot pytest
python -m pytest -v integration --atlas-release 22.2.113
```

## Download build artifacts

Open **Actions**, select a workflow, and click **Run workflow**. When the run finishes, open its summary and select the artifact under **Artifacts**.

| Workflow | Download |
| --- | --- |
| Generate type YAML for download | Choose an AnalysisBase release. The `yaml-<release>` artifact contains `types.yaml`. |
| Build packages for download | Download `dist-<release>` for R21, R22, or R25. Each archive contains the verified wheel and source distribution for that series. |

## Merge and release requirements

GitHub requires a pull request into `main` and a passing **Unit and integration tests** check on the up-to-date PR. The check covers the tooling unit tests and all three AnalysisBase series. After merge, CI tests the resulting `main` commit as well. Wait for its check to pass before creating a release tag. The repository's tag ruleset requires the same check on the tagged commit when creating or updating a tag.

The PyPI workflow rebuilds and tests all three distributions in the publication run. A failed or cancelled test blocks every upload. The two download workflows are read-only.

## Test a release

In **Actions → xAOD type packages → Run workflow**, choose `main` and leave the upload box unchecked for a dry run. Pull requests to `main`, published GitHub releases, and manual runs exercise all three series. Only an explicitly selected manual upload on `main` publishes to PyPI.

CI builds the tooling wheel from its source distribution and runs the Python tests against that wheel. Each series installs the same tooling wheel, runs CTest, extracts fresh YAML, builds a series-specific wheel and source distribution, and runs the installed-wheel query. R22 and R25 use the same PHYSLITE reference input in their respective AnalysisBase containers. CI saves the YAML and the verified distribution files as workflow artifacts.

| AnalysisBase release | PyPI test distribution | GitHub environment | Python import |
| --- | --- | --- | --- |
| 21.2.283 | rogerjanusiak-test-func-adl-servicex-xaodr21 | `pypi` | `func_adl_servicex_xaodr21` |
| 22.2.113 | rogerjanusiak-test-func-adl-servicex-xaodr22 | `pypi-r22` | `func_adl_servicex_xaodr22` |
| 25.2.80 | rogerjanusiak-test-func-adl-servicex-xaodr25 | `pypi-r25` | `func_adl_servicex_xaodr25` |

To publish to PyPI, check **Upload the three verified test distributions to PyPI** when starting a manual run on `main`. After all three queries pass, each publish job uploads the tested files for its own distribution. The run number supplies the prerelease number. Each [PyPI Trusted Publisher](https://pypi.org/manage/account/publishing/) uses owner `RogerJanusiak`, repository `func-adl-xaod-types`, workflow `release.yaml`, and the environment in the table.

## History and licensing

The three upstream default branches are ancestors of `main`. Their original branches and tags use the prefix `history/<source-repository>/`. The Python import namespaces and historical CLI names remain available for existing callers. The legacy coordinator's `test` command runs the same installed-wheel jet query as `xaod-types test`.

The [license overview](LICENSE) maps the upstream components to the [Apache and MIT license texts](LICENSES/). The template's `pyproject.toml.jinja` supplies metadata for the generated analysis packages.
