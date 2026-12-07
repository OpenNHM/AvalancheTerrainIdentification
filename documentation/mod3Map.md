# Module `mod3Map`

## Overview

The `mod3Map` module provides tools to map and classify terrain.

## `autoATESClassifier`

The `autoATESClassifier` classifies terrain into the four **Avalanche Terrain Exposure Scale (ATES)** classes,
`simple`, `challenging`, `complex` and `extreme`, based on slope angle, potential release areas (PRA), avalanche runout
(Flow-Py travel angle) and, optionally, forest density and forest interaction.

The autoATES v2.0 classifier was developed
by [Toft et al. (2023a)](https://doi.org/10.5194/nhess-2023-114); [Toft et al. (2023b)](https://github.com/AutoATES/AutoATES-v2.0/tree/main);
the implementation here follows that approach with minor modifications. For details on the underlying method, refer to
the two publications above.

### Modified Workflow

Compared to the publications mentioned above, we made the following changes (described in more detail in Hesselbach
(2023)[^1], [Huber et al. (2023)](https://arc.lib.montana.edu/snow-science/objects/ISSW2023_P2.48.pdf) and Spannring
(2024)[^2]):

- No overhead hazard is considered.
- Forest interaction: if a Flow-Py forest-interaction raster is available, it indicates how many forested cells an
  avalanche path has passed through. The autoATES classifier reclassifies cells, which are assigned to forest
  interaction value of `FORESTINT1` or higher, to a lower class. If a cell has a value higher than `FORESTINT2`, ATES
  class 3 is reclassified to ATES class 1.

### Input Files

The algorithm requires a digital elevation model, potential release areas (binary format), avalanche travel angle (in
°), and, optionally, a forest density layer and a forest-interaction layer. If `customPaths` is `True`, the paths to the
respective files are provided directly in the configuration file. If `customPaths` is `False`, the Inputs must follow
this folder structure:

```text
<avaDir>/
└── Inputs/
    ├── digital elevation model (*.tif or *.asc)
    ├── REL
    │   └── PRA raster (*.tif or *.asc)
    └── RES/ or FOREST/
        └── forest density raster (*.tif or *.asc; optional)
└── Outputs/
    └── com4FlowPy/
        └── peakFiles/
            └── res_<flowpyHash>/
                ├── travel-angle raster, filename contains "fpTravelAngleMax" (*.tif)
                └── forest-interaction raster, filename contains "forestInteraction" (*.tif; optional)            
```

Configuration parameters can be adjusted in `(local_)autoATESClassifierCfg.ini`.

### Output Files

The resulting ATES layer, together with intermediate results, is written to the `Outputs/autoATES` folder:

```text
<avaDir>/
└── Outputs/
    └── autoATES/
        ├── ates_gen.tif
        └── ...
```

---

## Regional Thalweg Analysis

The **regional thalweg analysis** tools visualize and statistically summarize simulated avalanche "thalwegs" e.g.,
derived from [AvaFrame::com4FlowPy](https://docs.avaframe.org/en/latest/moduleCom4FlowPy.html)
results. A thalweg is the central flow line (main direction) of a simulated avalanche path. These analyses can be used
to compare the avalanche terrain of various study areas and to represent the avalanche terrain two-dimensionally (e.g.,
see [Spannring et al. 2026](https://meetingorganizer.copernicus.org/EGU26/EGU26-10580.html)).

The tools produce three kinds of output:

- **2D representation** of an individual thalweg
- **map of thalwegs** of all thalwegs, overlaid on the DEM and a chosen simulation-result raster.
- [**AIMEC-style altitude/velocity
  plots**](https://docs.avaframe.org/en/latest/moduleAna3AIMEC.html#analysis-on-simulation-level-plots) along a thalweg.
- **Regional statistics** (boxplots and input vs. effective regression plots) summarizing a chosen variable (e.g.
  velocity, impact pressure,
  travel length, release area) across *all* simulated thalwegs, optionally classified by avalanche size class.

### Steps

For a given avalanche directory and simulation (`simhash`), `regionalThalwegAnalysisMain` performs the following steps:

1. Determines which thalweg (s) to plot:

- a single thalweg selected by `startRow`/`startCol` (a specific starting cell), **or**
- a single thalweg selected by `relId` (a specific release-area ID), **or**
- all thalwegs found for a given `centerOfVariable`, **or**
- all thalwegs for every available "center of" variant, if `centerOfVariable` is left empty.

2. Loads the corresponding pre-computed thalweg data (`.pickle` files, from `Outputs/<module>/peakFiles/
   res_<simhash>/thalwegData`), and derives an extended and resampled profile
   via AvaFrame's [preparePathGeneralMain](https://docs.avaframe.org/en/latest/moduleAna5Utils.html) and saves the
   extended profile (prefixed `extended_`) alongside the original pickle file. The simulated zDelta is added to the
   extended profile according to `zDeltaThalweg` (see below). If `clipExtendedThalwegToPath = True`, the extended
   profile is then clipped to its process path before it is saved
   (see [Clipping to the Process Path](#clipping-to-the-process-path)).
3. If `exportThalwegGeopackage = True` (in `[FLAGS]`), exports the thalwegs to a GeoPackage (see
   [GeoPackage Export](#geopackage-export)).
4. Generates the plots enabled via the `[FLAGS]` configuration (see below). The plots of all thalwegs (thalweg locations
   and statistic plots) are made separately for every center of variable.

### Clipping to the Process Path

The top and bottom extension of a thalweg can reach beyond the simulated process path (e.g. above the release area or
beyond the runout). If `clipExtendedThalwegToPath = True`, the extended thalweg itself is clipped before it is saved as
`extended_thalwegData_*.pickle`, so the clipped thalweg is also used in the maps (`plotAllThalwegLocations`/
`plotThalweg2D` with `2DExtendedThalwegs = True`, `plotThalwegLocation`), the altitude plot and the GeoPackage export
(attribute `processPath`: `pathPolygon` or the name of the raster). The statistics (e.g. `travelLengthMax`, maxima read
from result rasters) and the 2D thalweg plot (`plotThalweg2D`)
always only use the part within the process path.

The process path of a thalweg is

- the **path polygon of its release area** (`relId`) from the com4FlowPy output
  `res_<simhash>/*_pathPolygons.geojson` (written if `relIdPolygon` is in the `outputFiles` of com4FlowPy), or, if no
  path polygon is available (e.g. thalwegs per start cell),
- the cells with **flux > 0** (if no flux raster exists: cellCounts > 0) of the whole simulation.

 
---

## Plot Types

| Flag                      | Function                             | Description                                                                                                                                                                                                                                                                |
|---------------------------|--------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `plotThalweg2D`           | `plotThalweg2D`                      | Two-panel figure: a map of the DEM/hillshade with a chosen result raster (`plotVariable`) and the thalweg(s) drawn on top; below it, a longitudinal elevation profile annotated with the input `alpha` angle, the effective runout angle, and the velocity along the path. |
| `plotThalwegAltitude`     | `plotDFAThalwegAltitude`             | AIMEC-style velocity/thickness-along-thalweg plot, via AvaFrame's `outAIMEC.plotVelThAlongThalweg`.                                                                                                                                                                        |
| `plotThalwegLocation`     | `plotDFAGenerationLocation`          | Plots the DFA path-generation raster (default `fpTravelAngleMax`) together with the DEM and the thalweg profile, to visualize where and why the thalweg was generated.                                                                                                     |
| `plotAllThalwegLocations` | `plotThalweg2D(..., onlyField=True)` | Same as `plotThalweg2D`, but only the map panel (all thalweg locations), without a profile plot.                                                                                                                                                                           |
| `plotStatisticBoxplot`    | `plotBoxplot`                        | Boxplot/violin plot of a chosen statistic (`statisticVariable`, several variables separated by `\|` give one plot each, e.g. `travelLengthMax\|uMaxEffRatio`) across all thalwegs, with avalanche-size-class background shading.                                           |
| `plotStatisticRegression` | `plotEffectiveVsInputScatter`        | Scatter and regression plots of input vs. effective values (runout angle, travel angle, velocity) per study area and combined, the velocity plot with size class shading.                                                                                                  |


These are example plots:
![ThalwegLocation.png](../data/mod01Plots/ThalwegLocation.png)

**Figure 1:** `plotThalwegLocation`: Example of the location of an automatically generated avalanche thalweg. The
centered thalweg (black) is extended upslope (blue) and downslope (green) to obtain a complete thalweg from release to
runout. The line color indicates the local peak travel angle, while the magenta polygon outlines the release area. The
background shows the hillshaded DEM with elevation contours.

![thalweg2D.png](../data/mod01Plots/thalweg2D.png)

**Figure 2 (`plotThalweg2D`):** Example of a two-dimensional representation of the thalweg profile, showing elevation as
a function of distance along the thalweg. The red line represents the energy line height along the thalweg.

![thalwegBoxplot.png](../data/mod01Plots/thalwegBoxplot.png)
**Figure 3 (`plotStatisticBoxplot`):** Example boxplot of the simulated runout length distribution across all thalwegs
in four example study areas (Davos, number of avalanches = 2999; Livigno: number of avalanches = 1904; Rogers Pass, 
number of avalanches = 2374; Sellrain, number of release areas = 2757), on a
logarithmic axis. The colored bands show the avalanche size classes (1–5), allowing the regional runout-length
distribution to be related directly to avalanche size.


---

## GeoPackage Export

If the flag `exportThalwegGeopackage` is `True`, the thalwegs are written to
`Outputs/regionalThalwegPlot/thalwegs_<simHash>_<centerOf>.gpkg` (an existing file is replaced) for use in a GIS.
The coordinate reference system is taken from the DEM. The GeoPackage contains four layers:

| Layer                   | Geometry                        | Attributes                                                                                        |
|-------------------------|---------------------------------|---------------------------------------------------------------------------------------------------|
| `thalwegLines`          | one line per averaged thalweg   | thalweg ID (`centerOf`, `relId` or `startRow`/`startCol`), `nVertices`, `length2D`, values that exist once per thalweg (e.g. `alpha`, `exponent`, `numberGen`) |
| `thalwegPoints`         | one point per averaged vertex   | thalweg ID, `vertex` index, values per vertex (e.g. `s`, `z`, `zDelta`, `travelLength`)            |
| `extendedThalwegLines`  | one line per extended thalweg   | as `thalwegLines`, plus the values of the extension (e.g. `indStartMassAverage`, `indEndMassAverage`) |
| `extendedThalwegPoints` | one point per extended vertex   | thalweg ID, `vertex` index, `x`, `y`, `z`, `s`, `zdelta`, `velocity` of the extended thalweg      |

Vertices without valid coordinates are skipped. As column names in a GeoPackage are case-insensitive, of two
values whose names only differ in upper/lower case (e.g. `zDelta` and `zdelta`) only the first one is exported.

---

## Input Files

```text
<avaDir>/
├── Inputs/
│   ├── DEM.tif or DEM.asc
│   ├── RELID/
│   │   └── release area id raster (optional, for alphaEffRelTop)
│   └── RELJSON/
│       └── release-area polygon (*.shp or *.geojson; optional, for overlay)
└── Outputs/
    └── <modName>/
        └── peakFiles/
            └── res_<simhash>/
                ├── <result rasters> (e.g. zdelta, flux, fpTravelAngleMax, cellCounts)
                ├── *_pathPolygons.geojson (process path of every release area; optional, otherwise flux raster)
                └── thalwegData/
                    └── thalwegData_<centerOf>_<relId or startRow_startCol>.pickle
```

## Output Files

All plots and the GeoPackage are saved to `Outputs/regionalThalwegPlot`:

```text
<avaDir>/
└── Outputs/
    └── regionalThalwegPlot/
        ├── thalweg analysis plots (*.png)
        └── thalwegs_<simHash>_<centerOf>.gpkg   (if exportThalwegGeopackage = True)
```

The extended thalweg profiles (`extended_thalwegData_*.pickle`) are saved alongside the original pickle files in
`thalwegData/`. Besides the values of the averaged thalweg, they contain per point of the extended thalweg `x`, `y`,
`z`, `s`, `zdelta` and `velocity` (computed from `zdelta`: `velocity = sqrt(2 g zdelta)` in m/s).

## Effective alpha angle and max. velocity: computation options

The effective values are computed once per thalweg (`getEffectiveValues` in `regionalThalwegTools.py`) and are identical
in all plots. They are compared with the input values of the `com4FlowPy` simulation, which are saved in the thalweg
pickle file:

- input alpha angle (`alphaIn`): `alpha` of the thalweg file
- input max. velocity (`velocityIn`): computed from the input max. zDelta (`zDeltaMaxInput`), $v = \sqrt{2 g z_\delta}$

All parameters below are set in `workflows/runThalwegAnalysisCfg.ini` (or in your `local_runThalwegAnalysisCfg.ini`).
Parameters of the thalweg analysis go in the section `[mod3Map_regionalThalwegAnalysis_override]` and parameters of the
simulation go in `[com4FlowPy_com4FlowPy_override]`. If you change a `com4FlowPy` parameter, you need to rerun the
simulation. A change in the thalweg analysis section only needs the thalweg analysis to be rerun, because the extended
thalweg profiles are recomputed in every run.

### General: thalweg and process path

These settings affect **all** effective values:

| Parameter            | Section          | Effect                                                                                                                                                               |
|----------------------|------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `thalwegCenterOf`    | `com4FlowPy`     | Which averaged thalwegs are computed (`flux`, `energy`, `zdelta`); with `thalwegSaveRam = True` only `flux` is computed.                                             |
| `centerOfVariable`   | thalweg analysis | Which averaged thalweg is analysed: `CoF` (center of flux), `CoE` (center of energy), `CoZd` (center of zdelta); empty: all available ones. Added to the file names. |
| `thalwegReleaseArea` | `com4FlowPy`     | `True`: one thalweg per release area (process path = polygon of the release area); `False`: one thalweg per start cell (process path = all cells with flux > 0).     |

### Effective max. velocity

The effective max. velocity is computed from the maximum simulated zDelta along the averaged thalweg,
$v_{eff} = \sqrt{2 g \max (z_\delta)}$. The impact pressure is computed from this velocity, using `rho`. Choose the
simulated zDelta with **`zDeltaThalweg`** (thalweg analysis section):

| `zDeltaThalweg`      | Simulated zDelta along the thalweg                                                                                                      | Requirement (`com4FlowPy` section)                               | File name suffix |
|----------------------|-----------------------------------------------------------------------------------------------------------------------------------------|------------------------------------------------------------------|------------------|
| `averaged` (default) | flux weighted average zDelta of every generation (`zDelta` of the thalweg file)                                                         | `'zDelta'` in `thalwegVariables` (or `thalwegSaveRam = True`)    | `_zdAvgGen`      |
| `maxGeneration`      | maximum zDelta of all cells of every generation (`zDeltaMax` of the thalweg file)                                                       | `'zDeltaMax'` in `thalwegVariables` (or `thalwegSaveRam = True`) | `_zdMaxGen`      |
| `raster`             | values of the zdelta result raster along the thalweg (be aware: the maximum of **all** overlaid flow paths, not only this release area) | zdelta result raster (`outputFiles` contains `zDelta`)           | `_zdRaster`      |

`averaged` gives the lowest values and `raster` the highest. With `maxGeneration` and `raster` the effective velocity
can be higher than the velocity of the thalweg itself, because other flow paths in the same generation or other release
areas (raster) are included.

The plots that change with `zDeltaThalweg` have the file name suffix in the table above:

| Plot (flag)                                                                                          | What changes                                                                                            |
|------------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------|
| `plotThalweg2D`                                                                                      | red line $z^{vel}$ (velocity line height along the thalweg) and the $v_{max}$ label                     |
| `plotStatisticBoxplot` with `statisticVariable = velocity`, `impressure`, `zdelta` or `uMaxEffRatio` | boxplot values (`ThalwegStatistic_*_<statisticVariable>_<centerOf>_<suffix>.png`)                       |
| `plotStatisticRegression`                                                                            | velocity panel (`ThalwegRegression_Velocity…` / `…TravelAngleVelocity…`, the comparison plots included) |

The input max. velocity (`velocityMaxIn`), the runout length, the travel length and all alpha angles do not depend on
`zDeltaThalweg`.

### Effective alpha angle

There are four definitions of the effective alpha angle. All of them are computed in every run, so there is no switch in
the configuration. Choose between them by choosing the **plot**:

| Key                | Definition                                                                                                                                                                                     | Requirement                                                                              |
|--------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------|
| `alphaEff`         | runout angle along the **extended** thalweg, from its first to its last point within the process path (same section as the runout length `travelLengthMax`)                                    | –                                                                                        |
| `alphaEffRelTop`   | as `alphaEff`, but starting at the **highest cell of the release area** (its `s` is taken from the nearest point of the extended thalweg)                                                      | release area id raster in `Inputs/RELID` and `thalwegReleaseArea = True`                 |
| `alphaEffAveraged` | runout angle of the **averaged** (not extended) thalweg, from its first to its last point (z from the DEM at the averaged x, y)                                                                | –                                                                                        |
| `gammaEnd`         | averaged **travel angle of the last generation** of the thalweg (`gamma` of the thalweg file, i.e. the `com4FlowPy` travel angle at the runout end); nan for thalwegs with only one generation | `'gamma'` in `thalwegVariables` (or `thalwegSaveRam = True`) in the `com4FlowPy` section |

Where the alpha angles are used:

| Plot (flag)                                                 | Effective alpha angle                                                                                                                                                                                                                                                                                                                                                                       |
|-------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `plotThalweg2D`                                             | `alphaEff` ($\alpha_{eff}$, black dashed line in the profile); the input alpha angle is shown as a dotted line at the runout end                                                                                                                                                                                                                                                            |
| `plotStatisticRegression`                                   | one plot per definition against `alphaIn`: `ThalwegRegression_RunoutAngle_*` (`alphaEff`), `…_RunoutAngleReleaseTop_*` (`alphaEffRelTop`), `…_RunoutAngleAveraged_*` (`alphaEffAveraged`), `…_TravelAngleVelocity_*` left panel and `…_TravelAngleVelocityOverlay_*_comparison` top / left axis (`gammaEnd`); plus `…_RunoutAngleAveragedVsTravelAngle_*` (`alphaEffAveraged` vs. `gammaEnd`). If `gamma` is not saved, the travel angle plots are skipped. |
| `plotStatisticBoxplot`, `statisticVariable = alphaEffRatio` | `alphaIn` / `gammaEnd`                                                                                                                                                                                                                                                                                                                                                                      |
| `plotStatisticBoxplot`, `statisticVariable = alphaIn`       | input alpha angle only                                                                                                                                                                                                                                                                                                                                                                      |

### Summary: settings for the ratio effective / input

| Wanted value                                                             | Settings                                                                                                                                               |
|--------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------|
| boxplot of runout length and effective / input max. velocity (two plots) | `plotStatisticBoxplot = True`, `statisticVariable = travelLengthMax\|uMaxEffRatio`                                                                     |
| boxplot of effective / input max. velocity                               | `plotStatisticBoxplot = True`, `statisticVariable = uMaxEffRatio`, `zDeltaThalweg = averaged \| maxGeneration \| raster`                               |
| boxplot of input / effective alpha angle                                 | `plotStatisticBoxplot = True`, `statisticVariable = alphaEffRatio`; `gamma` must be saved (`thalwegSaveRam = True` or `'gamma'` in `thalwegVariables`) |
| scatter + regression of all alpha definitions and the velocity           | `plotStatisticRegression = True` (velocity panel depends on `zDeltaThalweg`)                                                                           |
| profile of a single thalweg with $\alpha_{eff}$ and $v_{max}$            | `plotThalweg2D = True` (optionally `relId` to choose the release area)                                                                                 |

---

[^1]: Hesselbach, C., 2023: Adaptation and Application of an Automated Avalanche Terrain Classification in Austria.
Masters’ Thesis, Universität für Bodenkultur, Wien.

[^2]: Spannring., P., 2024: Comparison of two avalanche terrain classification approaches:
Avalanche Terrain Exposure Scale - Classified Avalanche Terrain. Masters’ Thesis, University of Innsbruck.

---

Go back to [main documentation](../README.md).
