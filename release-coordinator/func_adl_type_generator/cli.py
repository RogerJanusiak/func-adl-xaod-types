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


def build_distributions(args):
    with TemporaryDirectory() as scratch:
        project = Path(scratch) / "package"
        generate_package(args.model, args.version, project, args.distribution_prefix)
        subprocess.run(
            [sys.executable, "-m", "build", str(project), "--outdir", str(args.dist_dir.resolve())],
            check=True,
        )


def test_wheel(args):
    wheel = args.wheel.resolve(strict=True)
    if wheel.suffix != ".whl":
        raise ValueError(f"Expected a wheel file, got {wheel}")
    query = Path(__file__).resolve().with_name("query.py")
    with TemporaryDirectory() as scratch:
        env = EnvBuilder(with_pip=True)
        env.create(scratch)
        python = Path(scratch) / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        subprocess.run(
            [str(python), "-m", "pip", "install", str(wheel), "func-adl-xAOD[local]", "uproot"],
            check=True,
        )
        subprocess.run([str(python), str(query), args.release], check=True)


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
        test_wheel(args)
    return 0
