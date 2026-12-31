PYTHON ?= python
GPX ?= demo/route.gpx
DEM ?= build/demo.npz
OSM ?= demo/roads.osm
SCALE ?= 8
INTERVAL ?= 20
TOLERANCE ?= .65
CORRIDOR ?= 0

.PHONY: map test field app
map: $(DEM)
	$(PYTHON) maps.py "$(GPX)" "$(DEM)" "$(OSM)" --scale $(SCALE) --interval $(INTERVAL) --tolerance $(TOLERANCE) --corridor $(CORRIDOR)

build/demo.npz: terrain.py
	mkdir -p build
	$(PYTHON) terrain.py

test: map build/demo.npz
	$(PYTHON) -m unittest discover -s tests -v

field app: map
	@command -v monkeyc >/dev/null || { echo "请安装 Connect IQ SDK 并将 bin 加入 PATH"; exit 1; }
	@test -f "$(CIQ_KEY)" || { echo "请设置 CIQ_KEY 指向本地开发者 DER 私钥"; exit 1; }
	monkeyc -f $@.jungle -d fr255 -y "$(CIQ_KEY)" -o build/$@.prg

.PHONY: syntax
syntax: map
	npm install --cache build/npm-cache --prefix build/parser --ignore-scripts --no-audit --no-fund --no-save prettier@3.6.2 @markw65/prettier-plugin-monkeyc@1.0.71
	node tests/parse.cjs tests/HillTrials.mc tests/NavTrials.mc source/*.mc app/*.mc field/*.mc city/*.mc tools/combined/*.mc tests/VectorField.mc build/generated/Offline.mc

.PHONY: sim
sim: map
	bash tests/simulator.sh

REAL_ARGS = GPX=build/real/route.gpx DEM=build/real/map.npz OSM=build/real/roads.osm SCALE=4 INTERVAL=40 TOLERANCE=1
.PHONY: real real-sim real-build
real real-sim real-build:
	bash tools/real-map.sh
	$(if $(filter real-build,$@),bash tools/cloud-build.sh,$(MAKE) $(if $(filter real-sim,$@),sim,map)) $(REAL_ARGS)

LONG_ARGS = GPX=build/long/route.gpx DEM=build/long/map.npz OSM=build/long/highways.osm SCALE=4 INTERVAL=40 TOLERANCE=1 CORRIDOR=250
.PHONY: long long-sim long-build
long long-sim long-build:
	bash tools/long-map.sh
	$(if $(filter long-build,$@),bash tools/cloud-build.sh,$(MAKE) $(if $(filter long-sim,$@),sim,map)) $(LONG_ARGS)
	$(PYTHON) -m tools.check_corridor

HK_ARGS = GPX=build/hk/route.gpx DEM=build/hk/map.npz OSM=build/hk/highways.osm SCALE=4 INTERVAL=40 TOLERANCE=1 CORRIDOR=250
.PHONY: hk hk-sim hk-build
hk hk-sim hk-build:
	bash tools/hk-map.sh
	$(if $(filter hk-build,$@),bash tools/cloud-build.sh,$(MAKE) $(if $(filter hk-sim,$@),sim,map)) $(HK_ARGS)
	$(PYTHON) -m tools.check_corridor hk

.PHONY: hk-nav
hk-nav: hk
	PYTHON="$(PYTHON)" bash tests/simulator.sh --hk-navigation

.PHONY: hk-dense-nav
hk-dense-nav:
	bash tools/hk-map.sh
	$(PYTHON) -m tools.dense_gpx
	$(MAKE) map $(filter-out GPX=%,$(HK_ARGS)) GPX=build/hk/dense.gpx
	PYTHON="$(PYTHON)" bash tests/simulator.sh --hk-navigation

.PHONY: hill-check hill-sim
hill-check:
	$(PYTHON) -m tools.hill_trials $(HILL_ARGS)
	$(PYTHON) -m tools.check_ascent build/holdout/results/reference.csv $(addprefix build/holdout/results/,fuji.json kaga.json cm6.json mantra.json)

hill-sim: hill-check
	bash tests/hill_sim.sh

.PHONY: hk-terrain hk-terrain-sim
hk-terrain:
	$(PYTHON) -m tools.hk_terrain $(HILL_ARGS)

hk-terrain-sim: hk-terrain
	bash tests/hill_sim.sh --hk-terrain
