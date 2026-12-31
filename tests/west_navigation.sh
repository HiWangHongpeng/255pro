#!/usr/bin/env bash
# 固定西山样本。为避免影响其他地图，在隔离的临时目录内重建。
set -euo pipefail
folder=${1:?解压后的西山样本目录}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/build"
cp "$folder"/{west.gpx,dem.npz,beijing-route.osm} "$work/build/"
tar cf - field app *.jungle *.xml source resources *.py Makefile tests tools |tar xf - -C "$work"
cd "$work"
make map GPX=build/west.gpx DEM=build/dem.npz OSM=build/beijing-route.osm SCALE=4 INTERVAL=20 TOLERANCE=1 CORRIDOR=250
bash tests/simulator.sh --west-navigation
