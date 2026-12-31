#!/usr/bin/env bash
set -euo pipefail
mkdir -p build/long
cd build/long
fetch() {
    local name=$1
    shift
    if [[ ! -s $name ]]; then
        curl -fsSL --retry 2 -A 'FR255Pro/0.3 offline map test' "$@" -o "$name.part"
        mv "$name.part" "$name"
    fi
}
fetch route.gpx https://raw.githubusercontent.com/pytrainer/pytrainer/e5603ddadfd8b74e13effd5906eab9d703b6ca5a/pytrainer/test/lib/gpxplus_sample.gpx
fetch tile.gz https://s3.amazonaws.com/elevation-tiles-prod/skadi/N43/N43W006.hgt.gz
echo '10e959dfab1d5fbbb6e12eed85acde9e227455f61755575a6520da747a8349c7  tile.gz
65bb30fb2b122db59bcf8ebb218db71fed1cf7a6605a97c0871afcbfd218df68  route.gpx' | sha256sum -c -
fetch highways.osm -G --data-urlencode 'data=[out:xml][timeout:60];way[highway](43.506,-5.665,43.548,-5.625);out body qt;>;out skel qt;' https://overpass-api.de/api/interpreter
sha256sum highways.osm
gzip -dc tile.gz > N43W006.hgt
cd ../..
python hgt.py build/long/N43W006.hgt -5.665 43.506 -5.625 43.548 build/long/map.npz
python tools/playback.py build/long
