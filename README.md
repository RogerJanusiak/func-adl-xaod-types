# ATLAS xAOD type packages for func_adl

This personal repository builds and tests the typed Python packages for ATLAS AnalysisBase R21, R22, and R25.

| Directory | Role |
| --- | --- |
| [`atlas-type-extractor/`](atlas-type-extractor/) | Extracts ATLAS type information from AnalysisBase into YAML. |
| [`python-package-generator/`](python-package-generator/) | Turns the YAML into installable typed Python packages. |
| [`release-coordinator/`](release-coordinator/) | Provides the shared `xaod-types` command and the installed-wheel query check. |

The GitHub Actions build and release workflows live in [`.github/workflows/`](.github/workflows/). The [xAOD query backend](https://github.com/iris-hep/func_adl_xAOD) is installed as a dependency.

Each upstream default branch is an ancestor of main. Branches and tags from the three sources use the prefix `history/<source-repository>/` to preserve their original commits and distinguish overlapping version numbers. The component directories retain their license files.

## Develop locally

Install the internal tooling once from the repository root:

```bash
python -m pip install -e '.[dev]'
python -m pytest python-package-generator/tests
```

The same CLI runs locally and in GitHub Actions. Extraction and query execution use Docker with the release's AnalysisBase image. The example builds R22 into a dedicated output directory.

```bash
xaod-types extract 22.2.113 model/types.yaml
xaod-types build model/types.yaml --version 0.1.0a1 --dist-dir dist/r22
xaod-types test 22.2.113 dist/r22/*.whl
```

The `test` command installs the selected wheel and query runtime into a temporary environment. Use `xaod-types --help` for the available commands. For a locally generated test distribution name, pass `--distribution-prefix rogerjanusiak-test-` to `build`.

## Test a release

1. In **Actions → xAOD type packages → Run workflow**, select `main` and leave the upload box unchecked for a dry run. Pull requests to main run R22. Manual runs build R21 (21.2.283), R22 (22.2.113), and R25 (25.2.80).
2. Each series extracts fresh YAML, builds a wheel and source distribution, installs the wheel in a clean environment, and runs a jet query using its generated types. The expected first jet momentum comes from the backend's reference tests. R25 exercises the same PHYSLITE input as R22 in the R25 container. The workflow saves the model and the tested distribution files as Actions artifacts.
3. Configure [PyPI Trusted Publishing](https://pypi.org/manage/account/publishing/) using owner `RogerJanusiak`, repository `func-adl-xaod-types`, and workflow `release.yaml`. Use the environment shown for each distribution. PyPI needs a distinct publisher configuration for each new project. For an existing project, add the publisher under **Manage project → Publishing**.
4. Start a new run with **Upload the three verified test distributions to PyPI** checked. After all three query jobs pass, each publish job uploads its own wheel and source distribution to PyPI. Each new workflow run receives a distinct prerelease version.

| PyPI distribution | GitHub environment | Python import |
| --- | --- | --- |
| rogerjanusiak-test-func-adl-servicex-xaodr21 | `pypi` | func_adl_servicex_xaodr21 |
| rogerjanusiak-test-func-adl-servicex-xaodr22 | `pypi-r22` | func_adl_servicex_xaodr22 |
| rogerjanusiak-test-func-adl-servicex-xaodr25 | `pypi-r25` | func_adl_servicex_xaodr25 |

Use a fresh Python environment when testing these distributions because they intentionally provide the production import names. GitHub runs the R22 check on pull requests. Enforcing it as a merge requirement on this private personal repository requires a GitHub plan that supports branch protection.
