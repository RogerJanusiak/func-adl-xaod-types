"""Command line interface shared by local development and GitHub Actions."""

import argparse
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from venv import EnvBuilder

from func_adl_servicex_type_generator import generate_package
from func_adl_types_atlas.build_xaod_edm import build_xaod_edm


def build_project(project: Path, dist_dir: Path):
    subprocess.run(
        [sys.executable, "-m", "build", str(project), "--outdir", str(dist_dir.resolve())],
        check=True,
    )


def build_distributions(args):
    with TemporaryDirectory() as scratch:
        project = Path(scratch) / "package"
        generate_package(args.model, args.version, project, args.distribution_prefix)
        build_project(project, args.dist_dir)


def run_wheel_query(release: str, wheel: Path, environment: Path):
    wheel = wheel.resolve(strict=True)
    if wheel.suffix != ".whl":
        raise ValueError(f"Expected a wheel file, got {wheel}")
    query = Path(__file__).resolve().with_name("query.py")
    EnvBuilder(with_pip=True).create(environment)
    python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    subprocess.run(
        [str(python), "-m", "pip", "install", "--force-reinstall", str(wheel), "func-adl-xAOD[local]", "uproot"],
        check=True,
    )
    subprocess.run([str(python), str(query), release], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    extract = commands.add_parser("extract", help="Extract fresh type YAML with AnalysisBase")
    extract.add_argument("release", help="AnalysisBase release version")
    extract.add_argument("output_file", type=Path)

    build = commands.add_parser("build", help="Build a wheel and source distribution from YAML")
    build.add_argument("model", type=Path)
    build.add_argument("--version", required=True, help="Package version before the release suffix")
    build.add_argument("--distribution-prefix", default="")
    build.add_argument("--dist-dir", type=Path, default=Path("dist"))

    test = commands.add_parser("test", help="Run a real xAOD query using an installed wheel")
    test.add_argument("release", help="AnalysisBase release version")
    test.add_argument("wheel", type=Path)

    args = parser.parse_args()
    if args.command == "extract":
        return build_xaod_edm(args.release, args.output_file)
    if args.command == "build":
        build_distributions(args)
    else:
        with TemporaryDirectory() as scratch:
            run_wheel_query(args.release, args.wheel, Path(scratch))
    return 0
