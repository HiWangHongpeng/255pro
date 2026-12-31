#!/usr/bin/env bash
set -euo pipefail
mkdir -p build/hk
cd build/hk
fetch() {
    local name=$1
    shift
    if [[ ! -s $name ]]; then
        curl -fsSL --retry 2 -A 'FR255Pro/0.4 offline map test' "$@" -o "$name.part"
        mv "$name.part" "$name"
    fi
}
fetch route.gpx https://raw.githubusercontent.com/rizafu/TrailArc/22f7297b574e105bdf51a3f42718a1aac054b7ef/public/gpx/hk100-2027-56k.gpx
fetch tile.gz https://s3.amazonaws.com/elevation-tiles-prod/skadi/N22/N22E114.hgt.gz
echo '18fb0d6bbe88c5032b36b197e9db9b3e933936b818fb666ec551b9be7e1c010e  tile.gz
a668f55a2fa09d29874fcf240446669654ebf19829b794fc550fa29d4c2158b1  route.gpx' | sha256sum -c -
fetch highways.osm -G --data-urlencode 'data=[out:xml][timeout:60];way[highway](22.352,114.274,22.459,114.388);out body qt;>;out skel qt;' https://overpass-api.de/api/interpreter
sha256sum highways.osm
gzip -dc tile.gz > N22E114.hgt
cd ../..
python hgt.py build/hk/N22E114.hgt 114.274 22.352 114.388 22.459 build/hk/map.npz
python tools/playback.py build/hk
