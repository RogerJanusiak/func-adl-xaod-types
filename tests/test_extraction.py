from pathlib import Path
import subprocess
import sys

import pytest
from func_adl_types_atlas import build_xaod_edm as extractor


@pytest.mark.parametrize("outcome", ["success", "empty", "missing", "docker_error"])
def test_extract_replaces_output_only_after_success(tmp_path, monkeypatch, outcome):
    output = tmp_path / "type model.yaml"
    output.write_text("previous model")
    monkeypatch.setattr(
        sys, "argv", ["atlas_type_file_generator", "25.2.80", str(output)]
    )

    def docker(command, *, check):
        assert check
        assert command[:4] == ["docker", "run", "--rm", "-v"]
        native = Path(extractor.__file__).parent / "native"
        assert command[4] == f"{native}:/workdir/func_adl_xaod_types:ro"
        staging, mount = command[6].split(":/workdir/")
        assert command[5] == "-v" and mount == "output:rw"
        assert command[7:] == [
            "gitlab-registry.cern.ch/atlas/athena/analysisbase:25.2.80",
            "bash",
            "/workdir/func_adl_xaod_types/scripts/build_run_incontainer.sh",
            output.name,
        ]
        if outcome != "missing":
            (Path(staging) / output.name).write_text(
                "" if outcome == "empty" else "new model"
            )
        if outcome == "docker_error":
            raise subprocess.CalledProcessError(1, command)

    monkeypatch.setattr(extractor.subprocess, "run", docker)
    if outcome == "success":
        assert extractor.main() == 0
    elif outcome == "docker_error":
        with pytest.raises(subprocess.CalledProcessError):
            extractor.main()
    else:
        with pytest.raises(RuntimeError, match="produced no type YAML"):
            extractor.main()
    assert output.read_text() == (
        "new model" if outcome == "success" else "previous model"
    )
    assert list(tmp_path.iterdir()) == [output]


def test_container_discovery_passes_headers_libraries_and_required_classes(tmp_path):
    import os
    import shutil

    bash = shutil.which("bash")
    if bash is None:
        pytest.skip("The AnalysisBase discovery script requires Bash")
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "required_classes.txt").write_text(
        "vector<ElementLink<xAOD::MuonContainer>>\n"
    )
    root = tmp_path / "root"
    (root / "include").mkdir(parents=True)
    (root / "include/JetContainer.h").touch()
    (root / "lib").mkdir()
    for name in ["libxAODJet.so", "libxAODJetDict.so", "libOther.so"]:
        (root / "lib" / name).touch()
    executable = tmp_path / "build/generate_types"
    executable.parent.mkdir()
    executable.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
    executable.chmod(0o755)
    script = (
        Path(extractor.__file__).parent / "native/scripts/run_on_atlas_containers.sh"
    )
    result = subprocess.run(
        [bash, str(script)],
        cwd=tmp_path,
        env={**os.environ, "ROOTCOREDIR": str(root)},
        check=True,
        text=True,
        capture_output=True,
    )
    assert result.stdout.splitlines() == [
        "-c",
        "xAOD::JetContainer",
        "-l",
        "libxAODJet",
        "-c",
        "vector<ElementLink<xAOD::MuonContainer>>",
    ]
