#!/usr/bin/env bash
# 同一地点的 Copernicus DEM GLO-30，保留文件用于断网复测。
set -euo pipefail
while read -r sample tile hash; do
    folder=build/$sample
    test -s "$folder/map.npz" && test -s "$folder/route.gpx" || {
        echo "请先执行 make $sample" >&2
        exit 1
    }
    file=$folder/cop.tif
    if [[ ! -s $file ]]; then
        name=Copernicus_DSM_COG_10_${tile}_00_DEM
        curl -fsSL --max-time 180 --retry 2 "https://copernicus-dem-30m.s3.amazonaws.com/$name/$name.tif" -o "$file.part"
        echo "$hash  $file.part" | sha256sum -c -
        mv "$file.part" "$file"
    fi
    echo "$hash  $file" | sha256sum -c -
done <<'DATA'
real N46_00_E013 a266346da2267c78cb33b106631cb516feade96e6a1427f3503c105e5befb413
long N43_00_W006 93918d51e7ed4d167adcf0362cd6d0fa9b79d7200da27c65a58ee8ebb792956e
hk N22_00_E114 b950ab75642d6684fe08c82b6aa3bb087c1d35acd229ef0e6e6586e1b0868fa3
DATA
python -m tools.compare_climbs
