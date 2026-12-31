#!/usr/bin/env bash
# 仅下载首次运行所需的公开文件，OSM 数据保持本地快照。
set -euo pipefail
mkdir -p build/real
cd build/real
fetch() {
    if [[ ! -s $1 ]]; then
        curl -fsSL --retry 2 -A 'FR255Pro/0.1 offline map test' "$2" -o "$1.part"
        mv "$1.part" "$1"
    fi
}
fetch route.gpx https://raw.githubusercontent.com/tkrajina/gpxpy/f8a8a9c9f0086ebc65f5c7ffb22deace91e172bf/test_files/Mojstrovka.gpx
fetch tile.gz https://s3.amazonaws.com/elevation-tiles-prod/skadi/N46/N46E013.hgt.gz
fetch roads.osm 'https://api.openstreetmap.org/api/0.6/map?bbox=13.734,46.426,13.753,46.440'
echo '476ac43deaceb30721b8c0ff4a04f5fec37bad9a64c8dc78f23a537305cc724a  tile.gz
ed9fe789e69b47349fda26001a68f5eddec878cd0d48b3c241811c2bfa2c7f7d  route.gpx' | sha256sum -c -
sha256sum roads.osm
gzip -dc tile.gz > N46E013.hgt
cd ../..
python hgt.py build/real/N46E013.hgt 13.734 46.426 13.753 46.440 build/real/map.npz
python tools/playback.py
if [[ ${CHECK_ELEVATION:-0} == 1 ]]; then
    fetch build/real/cop.tif https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N46_00_E013_00_DEM/Copernicus_DSM_COG_10_N46_00_E013_00_DEM.tif
    echo 'a266346da2267c78cb33b106631cb516feade96e6a1427f3503c105e5befb413  build/real/cop.tif' | sha256sum -c -
    python tools/check_elevation.py
fi
