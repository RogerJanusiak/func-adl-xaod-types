#!/bin/bash
set -e

source ~/release_setup.sh
sources="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

# The generator reads metadata relative to its working directory. Keep the
# source and build layout identical for a checkout and an installed wheel.
cd "$work"
cp -R "$sources"/{CMakeLists.txt,bin,include,metadata,scripts,src,tests} .
cmake -S . -B build
cmake --build build
(cd build && ctest --output-on-failure --no-tests=error)
bash scripts/run_on_atlas_containers.sh > "/workdir/output/$1"
