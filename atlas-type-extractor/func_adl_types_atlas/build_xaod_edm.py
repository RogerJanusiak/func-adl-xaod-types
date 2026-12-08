import argparse
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory


def build_xaod_edm(release: str, output_file: Path) -> int:
    """Extract a fresh type model inside the requested AnalysisBase release."""
    package = Path(__file__).resolve().parent
    sources = package / "_sources"
    if not sources.is_dir():
        sources = package.parent  # Editable checkout.
    output_file = output_file.resolve()
    output_file.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output_file.parent) as staging:
        staging_dir = Path(staging)
        # The container writes as its own user. Give it access to this staging directory.
        staging_dir.chmod(0o777)
        subprocess.run(
            [
                "docker", "run", "--rm",
                "-v", f"{sources}:/workdir/func_adl_xaod_types:ro",
                "-v", f"{staging_dir}:/workdir/output:rw",
                f"gitlab-registry.cern.ch/atlas/athena/analysisbase:{release}",
                "bash", "/workdir/func_adl_xaod_types/scripts/build_run_incontainer.sh",
                output_file.name,
            ],
            check=True,
        )
        temporary_output = staging_dir / output_file.name
        if not temporary_output.is_file() or temporary_output.stat().st_size == 0:
            raise RuntimeError(f"AnalysisBase {release} produced no type YAML")
        temporary_output.replace(output_file)
    return 0


def main():
    parser = argparse.ArgumentParser(description="Build the xAOD event data model")
    parser.add_argument("release", help="AnalysisBase release version")
    parser.add_argument("output_file", type=Path, help="Output YAML file path")
    args = parser.parse_args()
    return build_xaod_edm(args.release, args.output_file)
