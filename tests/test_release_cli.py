import os
from pathlib import Path
import subprocess
import sys

import pytest
from func_adl_type_generator import cli
from func_adl_type_generator import atlas_release_type_builder as legacy


def test_extract_dispatch(mocker):
    extract = mocker.patch.object(cli, "build_xaod_edm", return_value=0)
    mocker.patch.object(
        sys, "argv", ["xaod-types", "extract", "22.2.113", "model.yaml"]
    )
    assert cli.main() == 0
    extract.assert_called_once_with("22.2.113", Path("model.yaml"))


@pytest.mark.parametrize("failed", [False, True])
def test_build_from_model(tmp_path, mocker, failed):
    generate = mocker.patch.object(cli, "generate_package")
    build = mocker.patch.object(subprocess, "run")
    if failed:
        build.side_effect = subprocess.CalledProcessError(1, "build")
    mocker.patch.object(
        sys,
        "argv",
        [
            "xaod-types",
            "build",
            "input.yaml",
            "--version",
            "1.0",
            "--distribution-prefix",
            "test-",
            "--dist-dir",
            str(tmp_path),
        ],
    )
    if failed:
        with pytest.raises(subprocess.CalledProcessError):
            cli.main()
    else:
        assert cli.main() == 0
    project = generate.call_args.args[2]
    generate.assert_called_once_with(Path("input.yaml"), "1.0", project, "test-")
    build.assert_called_once_with(
        [sys.executable, "-m", "build", str(project), "--outdir", str(tmp_path)],
        check=True,
    )
    assert not project.parent.exists()


def test_wheel_query_uses_isolated_interpreter(tmp_path, mocker):
    wheel = tmp_path / "generated.whl"
    wheel.touch()
    builder = mocker.patch.object(cli, "EnvBuilder")
    run = mocker.patch.object(subprocess, "run")
    mocker.patch.object(sys, "argv", ["xaod-types", "test", "21.2.283", str(wheel)])
    assert cli.main() == 0
    builder.assert_called_once_with(with_pip=True)
    (directory,) = builder.return_value.create.call_args.args
    python = str(
        directory / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    )
    assert run.call_args_list == [
        mocker.call(
            [
                python,
                "-m",
                "pip",
                "install",
                "--force-reinstall",
                str(wheel),
                "func-adl-xAOD[local]",
                "uproot",
            ],
            check=True,
        ),
        mocker.call(
            [python, str(Path(cli.__file__).with_name("query.py")), "21.2.283"],
            check=True,
        ),
    ]
    assert not directory.exists()


def test_reject_invalid_wheel_before_creating_environment(tmp_path):
    wheel = tmp_path / "package.tar.gz"
    environment = tmp_path / "environment"
    with pytest.raises(FileNotFoundError):
        cli.run_wheel_query("22", wheel, environment)
    wheel.touch()
    with pytest.raises(ValueError, match="Expected a wheel"):
        cli.run_wheel_query("22", wheel, environment)
    assert not environment.exists()


@pytest.fixture
def legacy_command(monkeypatch):
    def invoke(*args, expected=0):
        monkeypatch.setattr(
            sys, "argv", ["atlas_release_type_builder", *map(str, args)]
        )
        with pytest.raises(SystemExit) as error:
            legacy.main()
        assert (error.value.code or 0) == expected

    return invoke


def test_legacy_release_lifecycle(tmp_path, legacy_command, mocker, capsys):
    release = "25.2.80"
    models = tmp_path / "models"
    packages = tmp_path / "packages"
    yaml_args = ["--type_json", models]
    args = [*yaml_args, "--type_package", packages]
    extract = mocker.patch.object(
        legacy, "build_xaod_edm", side_effect=lambda _, path: path.write_text("model")
    )
    generate = mocker.patch.object(
        legacy,
        "generate_package",
        side_effect=lambda _, version, path: path.mkdir(parents=True, exist_ok=True),
    )
    legacy_command("yaml", release, *yaml_args)
    legacy_command("build", release, *args)
    legacy_command("build", release, *args)
    model = models / f"{release}.yaml"
    extract.assert_called_once_with(release, model)
    generate.assert_called_once_with(model, "2.0.0a1", packages / release)
    legacy_command("build", release, "--clean", "--package_version", "3", *args)
    assert extract.call_count == generate.call_count == 2
    generate.assert_called_with(model, "3", packages / release)
    legacy_command("list", *args)
    row = next(line for line in capsys.readouterr().out.splitlines() if release in line)
    assert row.count("Yes") == 2
    other = models / "another.yaml"
    other.touch()
    legacy_command("delete", release, *args)
    legacy_command("delete", release, *args)
    assert other.exists() and not model.exists() and not (packages / release).exists()


def test_legacy_test_queries_built_wheel(tmp_path, legacy_command, mocker):
    project = tmp_path / "project"
    mocker.patch.object(legacy, "do_build_for_release", return_value=project)

    def build(source, dist):
        assert source == project
        dist.mkdir()
        (dist / "generated.whl").touch()

    mocker.patch.object(legacy, "build_project", side_effect=build)
    query = mocker.patch.object(legacy, "run_wheel_query")
    environment = tmp_path / "env"
    legacy_command("test", "25.2.80", "--test_dir", environment)
    release, wheel, env = query.call_args.args
    assert (release, wheel.name, env) == ("25.2.80", "generated.whl", environment)
    assert not wheel.parent.exists()


def test_legacy_missing_command(legacy_command):
    legacy_command(expected=1)


def test_legacy_module_entry_point(tmp_path):
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "func_adl_type_generator.atlas_release_type_builder",
            "-vv",
            "list",
            "--type_json",
            str(tmp_path),
            "--type_package",
            str(tmp_path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "Release Information" in result.stdout
