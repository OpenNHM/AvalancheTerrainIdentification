"""
Export the thalweg pickles of an AvaFrame::com4FlowPy run to a GeoPackage.

For the averaged thalwegs (thalwegData_<centerOf>_<relId>.pickle) and, if available, the extended thalwegs
(extended_thalwegData_<centerOf>_<relId>.pickle) one line layer (one line per release area with the values
that exist once per thalweg) and one point layer (one point per thalweg vertex with the values that exist per
vertex) are written.

Usage (from the AvalancheTerrainIdentification directory):
    python -m modules.mod3Map.thalwegToGeopackage <thalwegDataDir> <demFile> <outFile.gpkg>
"""

import argparse
import logging
import pathlib
import pickle

import geopandas as gpd
import numpy as np
import rasterio
from shapely.geometry import LineString

log = logging.getLogger(__name__)


def readRasterCrs(rasterPath: pathlib.Path):
    """
    read the coordinate reference system of a raster

    Parameters
    -----------
    rasterPath: pathlib.Path
        path to the raster (e.g. the DEM of the com4FlowPy run)

    Returns
    -----------
    crs: rasterio.crs.CRS
        coordinate reference system of the raster
    """
    try:
        with rasterio.open(rasterPath) as src:
            crs = src.crs
    except Exception as error:
        raise RuntimeError(f"Could not read the raster {rasterPath}: {error}") from error
    if crs is None:
        raise ValueError(f"The raster {rasterPath} has no coordinate reference system")
    return crs


def readThalwegPickle(picklePath: pathlib.Path) -> dict:
    """
    read one thalweg pickle

    Parameters
    -----------
    picklePath: pathlib.Path
        path to the thalweg pickle

    Returns
    -----------
    thalwegData: dict
        thalweg data, contains at least the coordinates "x" and "y"
    """
    try:
        with open(picklePath, "rb") as handle:
            thalwegData = pickle.load(handle)
    except Exception as error:
        raise RuntimeError(f"Could not read the thalweg file {picklePath}: {error}") from error
    for key in ("x", "y"):
        if key not in thalwegData:
            raise KeyError(f"The thalweg file {picklePath} has no key '{key}'")
    return thalwegData


def splitThalwegData(thalwegData: dict) -> tuple[dict, dict]:
    """
    split thalweg data into the values that exist once per thalweg and the values per vertex

    Parameters
    -----------
    thalwegData: dict
        thalweg data with the coordinates "x" and "y"

    Returns
    -----------
    thalwegValues: dict
        values that exist once per thalweg (e.g. alpha)
    vertexValues: dict
        1D arrays with one value per thalweg vertex (including x and y)
    """
    nVertices = np.asarray(thalwegData["x"]).size
    thalwegValues = {}
    vertexValues = {}
    for key, value in thalwegData.items():
        array = np.asarray(value)
        if array.ndim == 0:
            thalwegValues[key] = array.item()
        elif array.ndim == 1 and array.size == nVertices:
            vertexValues[key] = array
        else:
            log.warning("Key %s with shape %s fits neither thalweg nor vertices, it is not exported",
                        key, array.shape)
    return thalwegValues, vertexValues


def thalwegToFrames(relId: int, thalwegData: dict, crs) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
    """
    convert the data of one thalweg to one line and its vertex points

    Parameters
    -----------
    relId: int
        ID of the release area of the thalweg
    thalwegData: dict
        thalweg data with the coordinates "x" and "y"
    crs: rasterio.crs.CRS
        coordinate reference system of the coordinates

    Returns
    -----------
    lineFrame: geopandas.GeoDataFrame
        one line with the values per thalweg (empty if the thalweg has less than 2 valid vertices)
    pointFrame: geopandas.GeoDataFrame
        one point per valid vertex with the values per vertex
    """
    thalwegValues, vertexValues = splitThalwegData(thalwegData)
    valid = np.isfinite(vertexValues["x"]) & np.isfinite(vertexValues["y"])
    nValid = int(valid.sum())
    if nValid < valid.size:
        log.warning("Release area %d: %d of %d vertices have no valid coordinates and are not exported",
                    relId, valid.size - nValid, valid.size)

    x = vertexValues["x"][valid]
    y = vertexValues["y"][valid]
    pointData = {"relId": relId, "vertex": np.flatnonzero(valid)}
    pointData.update({key: values[valid] for key, values in vertexValues.items()})
    pointFrame = gpd.GeoDataFrame(pointData, geometry=gpd.points_from_xy(x, y), crs=crs)

    if nValid < 2:
        log.warning("Release area %d: less than 2 valid vertices, no line is exported", relId)
        return gpd.GeoDataFrame(geometry=[], crs=crs), pointFrame

    line = LineString(np.column_stack([x, y]))
    lineData = {"relId": [relId], "nVertices": [nValid], "length2D": [line.length]}
    lineData.update({key: [value] for key, value in thalwegValues.items()})
    lineFrame = gpd.GeoDataFrame(lineData, geometry=[line], crs=crs)
    return lineFrame, pointFrame


def collectThalwegs(thalwegDir: pathlib.Path, filePrefix: str, crs) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
    """
    convert all thalweg pickles with a file prefix to lines and points

    Parameters
    -----------
    thalwegDir: pathlib.Path
        directory with the thalweg pickles
    filePrefix: str
        the files <filePrefix>_<relId>.pickle are read
    crs: rasterio.crs.CRS
        coordinate reference system of the coordinates

    Returns
    -----------
    lines: geopandas.GeoDataFrame
        one line per thalweg (None if there is no file)
    points: geopandas.GeoDataFrame
        one point per thalweg vertex (None if there is no file)
    """
    lineFrames = []
    pointFrames = []
    for picklePath in sorted(thalwegDir.glob(f"{filePrefix}_*.pickle")):
        relIdText = picklePath.stem[len(filePrefix) + 1:]
        if not relIdText.isdigit():
            raise ValueError(f"No release area ID in the name of the thalweg file {picklePath}")
        lineFrame, pointFrame = thalwegToFrames(int(relIdText), readThalwegPickle(picklePath), crs)
        if len(lineFrame) > 0:
            lineFrames.append(lineFrame)
        pointFrames.append(pointFrame)
    if len(pointFrames) == 0:
        return None, None
    points = gpd.GeoDataFrame(gpd.pd.concat(pointFrames, ignore_index=True), crs=crs)
    if len(lineFrames) == 0:
        return None, points
    lines = gpd.GeoDataFrame(gpd.pd.concat(lineFrames, ignore_index=True), crs=crs)
    return lines, points


def writeLayer(frame: gpd.GeoDataFrame, outFile: pathlib.Path, layerName: str) -> None:
    """
    write a layer to a GeoPackage

    Parameters
    -----------
    frame: geopandas.GeoDataFrame
        features of the layer
    outFile: pathlib.Path
        path to the GeoPackage
    layerName: str
        name of the layer
    """
    try:
        frame.to_file(outFile, layer=layerName, driver="GPKG")
    except Exception as error:
        raise RuntimeError(f"Could not write the layer {layerName} to {outFile}: {error}") from error
    log.info("Layer %s: %d features written", layerName, len(frame))


def thalwegToGeopackageMain(
    thalwegDir: pathlib.Path, demFile: pathlib.Path, outFile: pathlib.Path, centerOf: str = "CoF",
    overwrite: bool = False
) -> dict:
    """
    export the averaged and (if available) the extended thalwegs of a com4FlowPy run to a GeoPackage

    Parameters
    -----------
    thalwegDir: pathlib.Path
        directory with the thalweg pickles (thalwegData folder in the com4FlowPy results)
    demFile: pathlib.Path
        raster in the coordinate reference system of the thalwegs (e.g. the DEM of the run)
    outFile: pathlib.Path
        path to the GeoPackage that is written
    centerOf: str
        center the thalwegs are computed with, as in the file names (CoF: center of flux)
    overwrite: bool
        if True an existing GeoPackage is replaced

    Returns
    -----------
    nFeatures: dict
        number of features per written layer
    """
    if not thalwegDir.is_dir():
        raise FileNotFoundError(f"The thalweg directory {thalwegDir} does not exist")
    if outFile.exists():
        if not overwrite:
            raise FileExistsError(f"{outFile} already exists, use overwrite to replace it")
        outFile.unlink()

    crs = readRasterCrs(demFile)
    layers = {"thalweg": f"thalwegData_{centerOf}", "extendedThalweg": f"extended_thalwegData_{centerOf}"}
    nFeatures = {}
    for layerName, filePrefix in layers.items():
        lines, points = collectThalwegs(thalwegDir, filePrefix, crs)
        if points is None:
            log.warning("No files %s_*.pickle in %s, layer %s is not written", filePrefix, thalwegDir,
                        layerName)
            continue
        if lines is not None:
            writeLayer(lines, outFile, f"{layerName}Lines")
            nFeatures[f"{layerName}Lines"] = len(lines)
        writeLayer(points, outFile, f"{layerName}Points")
        nFeatures[f"{layerName}Points"] = len(points)

    if len(nFeatures) == 0:
        raise FileNotFoundError(f"No thalweg files for centerOf = {centerOf} in {thalwegDir}")
    log.info("Thalwegs written to %s", outFile)
    return nFeatures


def initLogging(logFile: pathlib.Path) -> None:
    """
    log to the console and to a file

    Parameters
    -----------
    logFile: pathlib.Path
        path to the log file
    """
    handlers = [logging.StreamHandler(), logging.FileHandler(logFile, mode="w", encoding="utf-8")]
    logging.basicConfig(level=logging.INFO, format="%(module)s - %(levelname)s - %(message)s", handlers=handlers)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Export com4FlowPy thalweg pickles to a GeoPackage")
    parser.add_argument("thalwegDir", type=pathlib.Path, help="thalwegData folder of the com4FlowPy results")
    parser.add_argument("demFile", type=pathlib.Path, help="raster in the CRS of the thalwegs (DEM of the run)")
    parser.add_argument("outFile", type=pathlib.Path, help="GeoPackage to write")
    parser.add_argument("--centerOf", default="CoF", help="center of the thalwegs as in the file names")
    parser.add_argument("--overwrite", action="store_true", help="replace an existing GeoPackage")
    args = parser.parse_args()

    initLogging(args.outFile.with_suffix(".log"))
    thalwegToGeopackageMain(args.thalwegDir, args.demFile, args.outFile, args.centerOf, args.overwrite)
