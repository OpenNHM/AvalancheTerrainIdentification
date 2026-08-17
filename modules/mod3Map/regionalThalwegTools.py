"""
Tools/ help functions for regional thalweg plots
"""

import numpy as np
import pandas as pd
import geopandas as gpd
import pathlib
import rasterio
import logging
import os
import pickle
from shapely.geometry import LineString, Point

import modules.mod0Helper.helpFunctions as helper
import modules.mod0Helper.dataUtils as dataUtils

import avaframe.in2Trans.rasterUtils as rasterUtils
import avaframe.in3Utils.geoTrans as gT

# create local logger
log = logging.getLogger("avaframe.modules.regionalThalwegTools")


def searchResFolder(avalanchedir, module="com4FlowPy"):
    dir = avalanchedir / "Outputs" / module / "peakFiles"

    resFolders = []
    for filename in os.listdir(dir):
        if filename.startswith("res_"):
            resFolders.append(filename)
    if len(resFolders) == 0:
        message = f"No results {module} folder found in {dir}"
        log.error(message)
        raise FileNotFoundError(message)
    elif len(resFolders) > 1:
        oneResFolder = False
        simHash = ""
    elif len(resFolders) == 1:
        oneResFolder = True
        print(str(resFolders[0]).split("res_", 1))
        simHash = str(resFolders[0]).split("res_", 1)[1]
    return oneResFolder, simHash


def getRasterFile(path, variable="", ext=""):
    """
    search for raster (*.asc or *.tif) that contains a given variable in the filename
     if "ext" is given then search for that extent


    Parameters:
    -----------
    path: pathlib.Path
        path to raster file or folder containing raster
    variable: str
        part that is searched for (is contained in file name)
    ext: str
        extent of file

    Returns:
    -----------
    filePath: pathlib Path
        path to raster file in the folder
    """
    path = pathlib.Path(path)

    try:
        raster = rasterio.open(path)
        filePath = path
    except:
        if ext == "":
            files = sorted(list(path.glob(f"*{variable}.asc")))
            if len(files) == 0:
                files = sorted(list(path.glob(f"*{variable}.tif")))
            if len(files) == 0:
                message = f"No raster file with {variable} found in {path}."
                # log.error(message)
                raise FileNotFoundError(message)
            filePath = files[0]
        else:
            files = sorted(list(path.glob(f"*{variable}.{ext}")))
            if len(files) == 0:
                message = f"No {ext} file with {variable} and found in {path}."
                log.info(message)
                filePath = ""
            else:
                filePath = files[0]
    return filePath


def zDelta2velocity(zDelta):
    """compute velocity from energy line height

    Parameters
    -----------
    zDelta: numpy float or array
        energy line height

    Returns
    -----------
    velocity: numpy float or array
        velocity comuted frm zDelta
    """
    velocity = (zDelta * 2 * 9.81) ** 0.5
    return velocity


def velocity2pressure(velocity, rho):
    """compute pressure from velocity

    Parameters
    --------------
    velocity: numpy float or array
        velocity values
    rho: float
        density of snow

    Returns
    ----------------
    imppressure: numpy float or array
        computed pressure
    """
    pressure = rho * velocity**2 * 1e-3
    return pressure


def pressure2velocity(pressure, rho):
    """compute velocity from impact pressure (inverse of velocity2pressure)

    Parameters
    --------------
    pressure: numpy float or array
        pressure values [kPa]
    rho: float
        density of snow

    Returns
    ----------------
    velocity: numpy float or array
        velocity corresponding to the given pressure
    """
    velocity = np.sqrt(pressure * 1e3 / rho)
    return velocity


def readThalwegData(path, titleDict):
    """
    load thalweg data

    Parameters:
    -----------
    path: pathlib.Path
        OutputPath of the FlowPy simulation
    titleDict: dict
        contains

    Returns:
    -----------
    data: dict
        thalweg data of one thalweg
    """
    centerOf = titleDict["centerOf"]
    startRow = titleDict["startRow"]
    startCol = titleDict["startCol"]
    relId = titleDict["relId"]

    if startRow != "":
        filePath = pathlib.Path(f"{path}/thalwegData_{centerOf}_{startRow}_{startCol}.pickle")
    else:
        filePath = pathlib.Path(path) / (f"thalwegData_{centerOf}_{relId}.pickle")
    if filePath.is_file():
        data = np.load(filePath, allow_pickle="TRUE")
    else:
        message = f"No thalwegdata exist averaged with {centerOf} for starcell with row {startRow} and column {startCol} in {path}"
        log.error(message)
        raise FileNotFoundError(message)
    return data


def getOutFileNamePartly(titleDict, allThalwegs=False):
    """
    make name for outputfile

    Paramaters
    -------------
    titleDict: dict
        contains parameters of avalanche path
    allThalwegs: bool
        if True, no specification for one path is used

    Returns
    -------------
    outFileNamePart: str
        name for outputfile
    """
    centerOf = titleDict["centerOf"]
    startRow = titleDict["startRow"]
    startCol = titleDict["startCol"]
    relId = titleDict["relId"]
    simhash = titleDict["simHash"]

    if allThalwegs:
        outFileNamePart = f"{simhash}_{centerOf}"
    elif relId != "":
        outFileNamePart = f"{simhash}_{centerOf}_{relId}"
    else:
        outFileNamePart = f"{simhash}_{centerOf}_{startRow}_{startCol}"

    return outFileNamePart


def interpolateValueFromAveragedToExtended(
    averagedProfile, extendedProfile, variable, startValue=0.0, endValue=0.0, indStart=None, indEnd=None
):
    """
    Interpolate a variable from the averaged profile to the extended profile.

    The variable is interpolated from the averaged profile onto the resampled
    extended profile using the cumulative distance s. Only the section between
    indStart and indEnd is interpolated. Values before indStart are set to
    startValue and values after indEnd are set to endValue.

    Parameters
    ----------
    averagedProfile : dict
        Dictionary containing the averaged profile. Must contain the cumulative
        distance "s" and the variable specified by variable.
    extendedProfile : dict
        Dictionary containing the extended, resampled profile. Must contain the
        cumulative distance "s". The interpolated variable is added to this
        dictionary.
    variable : str
        Name of the variable to interpolate.
    startValue : float, optional
        Value assigned to all points before indStart. Default is 0.0.
    endValue : float, optional
        Value assigned to all points after indEnd. Default is 0.0.
    indStart : int, optional
        Index of the first point in extendedProfile for which interpolation
        is performed. If None, interpolation starts at the beginning of the
        profile.
    indEnd : int, optional
        Index after the last point in extendedProfile for which interpolation
        is performed. If None, interpolation is performed until the end of
        the profile.

    Returns
    -------
    dict
        The extendedProfile dictionary with the interpolated variable stored
        under the key specified by variable.
    """

    sAvg = averagedProfile["s"]
    varAvg = averagedProfile[variable]
    sExt = extendedProfile["s"]

    # Default to the whole profile
    if indStart is None:
        indStart = 0
    if indEnd is None:
        indEnd = len(sExt)

    # Allocate output and fill with boundary values
    varExt = np.full(len(sExt), endValue, dtype=float)
    varExt[:indStart] = startValue

    # Interpolate only on the requested section
    sExtShort = sExt[indStart:indEnd]
    if len(sExtShort) >= 1:
        sExtShort = sExtShort - sExtShort[0]

    if len(sAvg) > 1:
        varExt[indStart:indEnd] = np.interp(
            sExtShort,
            sAvg,
            varAvg,
            left=startValue,
            right=endValue,
        )

    extendedProfile[variable] = varExt

    return extendedProfile


def getThalwegValuesFromRaster(rasterFile, x, y, interp="bilinear"):
    """
    project thalweg coordinates to raster and extract values

    Parameters
    ----------
    rasterFile : str, pathlib Path or dict
        path to raster file or raster dict (as returned by rasterUtils.readRaster)
    x: np array
        x coordinates of thalweg
    y: np array
        y coordinates of thalweg
    interp: str
        interpolation method: "bilinear" or "nearest" (e.g. for raster containing ids)

    Returns
    ------------
    thalwegValues: np array
        values along thalweg read from raster
    """
    if isinstance(rasterFile, dict):
        rasterDict = rasterFile
    else:
        rasterDict = rasterUtils.readRaster(rasterFile)
    header = rasterDict["header"]
    rasterValues = rasterDict["rasterData"]
    rasterValues = np.where(rasterValues > 0, rasterValues, 0)

    thalwegValues, _ = gT.projectOnGrid(
        x,
        y,
        rasterValues,
        csz=header["cellsize"],
        xllc=header["xllcenter"],
        yllc=header["yllcenter"],
        interp=interp,
    )
    return thalwegValues


def getFluxRasterFile(pathOutput):
    """
    get the raster file that defines the affected area of the simulation (flux, if not available: cellCounts)

    Parameters
    --------------
    pathOutput: pathlib Path
        path to Output folder

    Returns
    --------------
    file: pathlib Path
        path to the flux (or cellCounts) raster
    """
    try:
        file = getRasterFile(pathOutput, variable="flux")
    except FileNotFoundError:
        file = getRasterFile(pathOutput, variable="cellCounts")
    return file


def getPathPolygons(pathToOutput):
    """read the process path polygons (one per release area, column PRA_id)

    Parameters
    --------------
    pathToOutput: pathlib Path
        path to the simulation results

    Returns
    --------------
    pathPolygons: geopandas GeoDataFrame or None
        process path polygons, None if no *_pathPolygons.geojson exists
    """
    pathPolygonFiles = sorted(pathlib.Path(pathToOutput).glob("*_pathPolygons.geojson"))
    if len(pathPolygonFiles) == 0:
        log.warning(f"No *_pathPolygons.geojson found in {pathToOutput}.")
        return None
    polygons = gpd.read_file(pathPolygonFiles[0])
    return polygons


def getRelIdFromThalwegFile(fileName):
    """get the release area id from a thalweg file name

    thalwegData_<centerOf>_<relId>.pickle (or extended_thalwegData_...) contains the release area id,
    thalwegData_<centerOf>_<startRow>_<startCol>.pickle does not

    Returns
    --------------
    relId: int or None
        release area id, None if the thalweg is defined by its start cell
    """
    stem = pathlib.Path(fileName).stem.removeprefix("extended_")
    nameParts = stem.split("_")
    if len(nameParts) == 3:
        return int(nameParts[2])
    return None


def getProfileInPath(pathOutput, profile, relId=None, pathPolygons=None):
    """
    get location and profile within the process path

    If the release area id (relId) and the process path polygons are available, the process path is the
    polygon of this release area. Otherwise all cells with flux > 0 (of all release areas, if no flux raster
    exists: cellCounts > 0) are used.
    Starting from the mass averaged part of the profile (indStartMassAverage to indEndMassAverage, if not
    given: the whole profile), the points are kept as long as they are within the process path (the profile
    ends at the last point within the process path). The mass averaged part is not clipped, s is recomputed
    (starting with 0) and the indices of the mass averaged part are updated.

    Parameters
    --------------
    pathOutput: pathlib Path
        path to Output folder
    profile: dict
        contains profile parameters (at least x and y, values per point: z, s, zdelta, velocity)
    relId: int or None
        release area id of the thalweg
    pathPolygons: geopandas GeoDataFrame or None
        process path polygons (see getPathPolygons)

    Returns
    --------------
    profileInPath: dict
        profile within the process path (the other values of profile are kept), "processPath" contains
        what defines the process path ("pathPolygon" or the name of the raster)
    indInPath: numpy array
        indices of the original profile that are within the process path
    """
    x = np.asarray(profile["x"], dtype=float)
    y = np.asarray(profile["y"], dtype=float)
    nPoints = x.size
    if nPoints == 0:
        return dict(profile), np.array([], dtype=int)

    processPath = None
    if relId is not None and pathPolygons is not None:
        processPath = pathPolygons.loc[pathPolygons["PRA_id"] == relId, "geometry"]
        if len(processPath) != 1:
            log.warning(
                f"{len(processPath)} process paths with id {relId} found, the flux raster is used instead."
            )
            processPath = None

    if processPath is not None:
        pointsThalweg = gpd.GeoSeries(gpd.points_from_xy(x, y))
        inPath = pointsThalweg.covered_by(processPath.iloc[0]).to_numpy()
        source = "pathPolygon"
    else:
        file = getFluxRasterFile(pathOutput)
        log.info(f"As process path, the raster {file.name} is used.")

        # value of the nearest cell (nan outside the raster)
        inPath = getThalwegValuesFromRaster(file, x, y, interp="nearest") > 0
        source = file.stem

    indEnd = min(int(profile.get("indEndMassAverage", nPoints - 1)), nPoints - 1)
    indStart = min(max(int(profile.get("indStartMassAverage", 0)), 0), indEnd)

    # continuous part of the profile within the process path, starting from the mass averaged part
    iFirst = indStart
    while iFirst > 0 and inPath[iFirst - 1]:
        iFirst -= 1
    iLast = indEnd
    while iLast < nPoints - 1 and inPath[iLast + 1]:
        iLast += 1

    pointKeys = [
        key
        for key in ["x", "y", "z", "s", "zdelta", "velocity"]
        if key in profile and np.size(profile[key]) == nPoints
    ]
    clipped = {key: np.asarray(profile[key], dtype=float)[iFirst : iLast + 1] for key in pointKeys}
    clipped["s"] = np.append([0], gT.computeLengthOfLine2D(clipped["x"], clipped["y"]))

    profileInPath = dict(profile)
    profileInPath.update(clipped)
    profileInPath["indStartMassAverage"] = indStart - iFirst
    profileInPath["indEndMassAverage"] = indEnd - iFirst
    profileInPath["processPath"] = source
    indInPath = np.arange(iFirst, iLast + 1)
    return profileInPath, indInPath


def getMaxImpactPressureThalweg(dataThalweg, rho=200):
    """
    get the maximum impact pressure along a thalweg (computed from the maximum zdelta)

    Parameters
    ----------
    dataThalweg : dict
        thalweg data containing "zdelta" or "zDelta"
    rho : float
        density of the avalanche [kg/m³]

    Returns
    -------
    float
        maximum impact pressure [kPa] along the thalweg, np.nan if no zdelta is available
    """
    zDelta = dataThalweg.get("zdelta", dataThalweg.get("zDelta"))
    if zDelta is None:
        return np.nan
    zDelta = np.asarray(zDelta, dtype=float)
    if zDelta.size == 0 or np.all(np.isnan(zDelta)):
        return np.nan
    velocityMax = helper.zDelta2velocity(np.nanmax(zDelta))
    pressureMax = helper.velocity2pressure(velocityMax, rho)
    return pressureMax


def getSizeClass(values, cfgSize, varLabel):
    """
    get the avalanche size class (1 - 5) of values, using the size class boundaries
    {varLabel}Size1Max ... {varLabel}Size4Max (technical scheme, same classes as in the
    statistic boxplots): [0, Size1Max) -> 1, ..., >= Size4Max -> 5

    Parameters
    ----------
    values : float or array-like
        values that are classified (e.g. impact pressure [kPa], release area [m²])
    cfgSize : configparser SectionProxy
        SIZECLASS section containing the size class boundaries
    varLabel : str
        prefix of the size class boundaries in cfgSize, e.g. "impressure" (destructive size)
        or "relArea" (release area size)

    Returns
    -------
    np.ndarray
        size class per value (float, np.nan where the value is not valid)
    """
    values = np.atleast_1d(np.asarray(values, dtype=float))
    bounds = [cfgSize.getfloat(f"{varLabel}Size{i}Max") for i in range(1, 5)]
    size = (np.digitize(values, bounds) + 1).astype(float)
    size[~np.isfinite(values) | (values < 0)] = np.nan
    return size


def getRunoutLengthThalweg(pathOutput, dataExtended, relId=None, pathPolygons=None):
    """
    get the runout length of a thalweg: horizontal length of the extended thalweg within its process path
    (same as travelLengthMax in the statistic boxplots, see getProfileInPath): the path polygon of the
    release area, if not available the cells with flux > 0

    Parameters
    ----------
    pathOutput : pathlib Path
        path to Output folder of the simulation
    dataExtended : dict or None
        extended thalweg data (containing x, y, z)
    relId : int or None
        release area id of the thalweg
    pathPolygons : geopandas GeoDataFrame or None
        process path polygons (see getPathPolygons)

    Returns
    -------
    float
        runout length [m], np.nan if it can not be derived
    """
    if dataExtended is None or len(np.atleast_1d(dataExtended["x"])) == 0:
        return np.nan
    profileInPath, _ = getProfileInPath(pathOutput, dataExtended, relId, pathPolygons)
    s = np.atleast_1d(profileInPath.get("s", []))
    if len(s) == 0:
        return np.nan
    return float(s[-1])


def loadExtendedThalweg(thalwegFile, data):
    """
    get the extended thalweg data that belongs to a thalweg data file

    Parameters
    ----------
    thalwegFile : pathlib Path
        thalweg data file (extended_thalwegData_* or thalwegData_*)
    data : dict
        data that is read from thalwegFile

    Returns
    -------
    dict or None
        extended thalweg data, None if there is no extended file
    """
    if thalwegFile.name.startswith("extended_"):
        return data
    extendedFile = thalwegFile.parent / f"extended_{thalwegFile.name}"
    if not extendedFile.is_file():
        log.warning(f"No extended thalweg data {extendedFile.name}: runout size is not derived for this thalweg.")
        return None
    return np.load(extendedFile, allow_pickle="TRUE")


def getRelAreaThalweg(dataThalweg, relId, relAreaInfo):
    """
    get the release area [m²] of a thalweg: looked up with the release area id, or
    (if no id is available) read from the release area raster / polygons at the start of the (averaged) thalweg

    Parameters
    ----------
    dataThalweg : dict
        thalweg data (averaged or extended)
    relId : int or None
        release area id of the thalweg
    relAreaInfo : dict
        release areas (see getRelAreaInfo)

    Returns
    -------
    float
        release area [m²], np.nan if it can not be derived
    """
    if relId is not None and relId in relAreaInfo["perId"]:
        return relAreaInfo["perId"][relId]
    x = np.atleast_1d(dataThalweg["x"])
    y = np.atleast_1d(dataThalweg["y"])
    if len(x) == 0:
        return np.nan
    indStart = dataThalweg.get("indStartMassAverage", 0)
    xStart = x[indStart: indStart + 1]
    yStart = y[indStart: indStart + 1]
    if relAreaInfo["raster"] is not None:
        area = getThalwegValuesFromRaster(relAreaInfo["raster"], xStart, yStart, interp="nearest")[0]
    else:
        polygons = relAreaInfo["polygons"]
        inPolygon = polygons.geometry.contains(Point(xStart[0], yStart[0])).to_numpy()
        area = polygons["relArea"].to_numpy()[inPolygon][0] if inPolygon.any() else np.nan
    return area if area > 0 else np.nan


def saveExtPickle(profileExtended, inFileName):
    """
    save dictionary as pickle file, the filename is modified with an "extended"

    Parameters
    ----------
    profileExtended : dict
        dictionary that is saved
    inFileName : pathlib Path
        file name that is modified with an "extended"
    """
    dir = inFileName.parent
    fileName = inFileName.stem
    outFileName = dir / f"extended_{fileName}.pickle"

    with open(outFileName, "wb") as handle:
        pickle.dump(profileExtended, handle, protocol=pickle.HIGHEST_PROTOCOL)


def splitThalwegData(thalwegData, vertexKeys=None):
    """
    split thalweg data into the values that exist once per thalweg and the values per thalweg vertex

    Values that are neither a single value nor a 1D array with one value per vertex are not returned.

    Parameters
    -----------
    thalwegData: dict
        thalweg data of one thalweg, contains at least the coordinates "x" and "y"
    vertexKeys: list or None
        if given, only these keys (and "x", "y") are returned as values per vertex.

    Returns
    -----------
    thalwegValues: dict
        values that exist once per thalweg (e.g. alpha, exponent)
    vertexValues: dict
        1D numpy arrays with one value per thalweg vertex (including "x" and "y")
    """
    nVertices = np.asarray(thalwegData["x"]).size
    if vertexKeys is not None:
        vertexKeys = set(vertexKeys) | {"x", "y"}
    thalwegValues = {}
    vertexValues = {}
    for key, value in thalwegData.items():
        array = np.asarray(value)
        if array.ndim == 0:
            thalwegValues[key] = array.item()
        elif array.ndim == 1 and array.size == nVertices and (vertexKeys is None or key in vertexKeys):
            vertexValues[key] = array
        else:
            log.debug(f"Thalweg value {key} with shape {array.shape} is not exported")
    return thalwegValues, vertexValues


def addColumnsCaseInsensitive(columns, newColumns):
    """
    add columns to a column dictionary, skipping names that differ from an existing name only in upper/lower case
    (column names in a GeoPackage are case-insensitive, e.g. zDelta and zdelta can not be written to one layer)

    Parameters
    -----------
    columns: dict
        existing columns (column name: values)
    newColumns: dict
        columns that are added (column name: values)

    Returns
    -----------
    columns: dict
        updated columns
    """
    existingNames = {name.lower(): name for name in columns}
    for name, values in newColumns.items():
        if name.lower() in existingNames:
            log.debug(
                f"Column {name} is not exported, because {existingNames[name.lower()]} already exists "
                "(column names in a GeoPackage are case-insensitive)"
            )
            continue
        columns[name] = values
        existingNames[name.lower()] = name
    return columns


def getThalwegIdValues(titleVariables):
    """
    get the values that identify a thalweg (center of variable and release area ID or start cell)

    Parameters
    -----------
    titleVariables: dict
        contains "centerOf", "relId", "startRow" and "startCol" of the thalweg ("" if not used)

    Returns
    -----------
    idValues: dict
        the identifying values that are not empty, numbers are converted to int
    """
    idValues = {}
    for key in ["centerOf", "relId", "startRow", "startCol"]:
        value = str(titleVariables[key])
        if value != "":
            idValues[key] = int(value) if value.isdigit() else value
    return idValues


def thalwegToGeoDataFrames(thalwegData, idValues, crs, vertexKeys=None):
    """
    convert the data of one thalweg to one line and one point per vertex

    Parameters
    -----------
    thalwegData: dict
        thalweg data of one thalweg, contains at least the coordinates "x" and "y"
    idValues: dict
        values that identify the thalweg (e.g. centerOf, relId), added to the line and to every point
    crs: rasterio.crs.CRS or None
        coordinate reference system of the thalweg coordinates
    vertexKeys: list or None
        if given, only these keys (and "x", "y") are exported as values per vertex (see splitThalwegData)

    Returns
    -----------
    lineFrame: geopandas.GeoDataFrame or None
        one line with the values that exist once per thalweg, the number of vertices and the 2D length
        (None if the thalweg has less than 2 vertices with valid coordinates)
    pointFrame: geopandas.GeoDataFrame or None
        one point per vertex with the values per vertex and the vertex index
        (None if the thalweg has no vertex with valid coordinates)
    """
    thalwegValues, vertexValues = splitThalwegData(thalwegData, vertexKeys=vertexKeys)
    valid = np.isfinite(vertexValues["x"]) & np.isfinite(vertexValues["y"])
    nValid = int(valid.sum())
    if nValid < valid.size:
        log.warning(
            f"Thalweg {idValues}: {valid.size - nValid} of {valid.size} vertices have no valid "
            "coordinates and are not exported"
        )
    if nValid == 0:
        return None, None

    x = vertexValues["x"][valid]
    y = vertexValues["y"][valid]
    pointColumns = {key: np.full(nValid, value) for key, value in idValues.items()}
    pointColumns["vertex"] = np.flatnonzero(valid)
    pointColumns = addColumnsCaseInsensitive(
        pointColumns, {key: values[valid] for key, values in vertexValues.items()}
    )
    pointFrame = gpd.GeoDataFrame(pointColumns, geometry=gpd.points_from_xy(x, y), crs=crs)

    if nValid < 2:
        log.warning(f"Thalweg {idValues}: less than 2 vertices with valid coordinates, no line is exported")
        return None, pointFrame

    line = LineString(np.column_stack([x, y]))
    lineColumns = {key: [value] for key, value in idValues.items()}
    lineColumns["nVertices"] = [nValid]
    lineColumns["length2D"] = [line.length]
    lineColumns = addColumnsCaseInsensitive(
        lineColumns, {key: [value] for key, value in thalwegValues.items()}
    )
    lineFrame = gpd.GeoDataFrame(lineColumns, geometry=[line], crs=crs)
    return lineFrame, pointFrame


def exportThalwegsToGeopackage(fileDict, crs, outFile):
    """
    export the averaged and the extended thalwegs to one GeoPackage

    Four layers are written:
        - thalwegLines, thalwegPoints: the averaged thalwegs (as saved by com4FlowPy)
        - extendedThalwegLines, extendedThalwegPoints: the extended and resampled thalwegs
    The line layers contain one line per thalweg with the values that exist once per thalweg (e.g. alpha),
    the point layers one point per thalweg vertex with the values per vertex (e.g. s, z, zdelta, velocity).

    An existing GeoPackage is replaced.

    Parameters
    -----------
    fileDict: dict
        one entry per thalweg (as created in regionalThalwegAnalysis.regionalThalweg2DPlotMain) with
        "pathDict" (containing "titleVariables"), "thalwegDataAveraged" (averaged thalweg data) and
        "thalwegData" (extended thalweg data)
    crs: rasterio.crs.CRS or None
        coordinate reference system of the thalweg coordinates (e.g. of the DEM)
    outFile: pathlib.Path
        path to the GeoPackage

    Returns
    -----------
    nFeatures: dict
        number of features per written layer
    """
    outFile = pathlib.Path(outFile)
    if crs is None:
        log.warning(f"No coordinate reference system available, {outFile} is written without one")

    # layer name: (key of the thalweg data in fileDict, keys exported per vertex (None: all))
    layerData = {
        "thalweg": ("thalwegDataAveraged", None),
        "extendedThalweg": ("thalwegData", ["x", "y", "z", "s", "zdelta", "velocity"]),
    }
    frames = {f"{layer}{geomType}": [] for layer in layerData for geomType in ["Lines", "Points"]}
    for thalwegDict in fileDict.values():
        idValues = getThalwegIdValues(thalwegDict["pathDict"]["titleVariables"])
        for layer, (dataKey, vertexKeys) in layerData.items():
            lineFrame, pointFrame = thalwegToGeoDataFrames(
                thalwegDict[dataKey], idValues, crs, vertexKeys=vertexKeys
            )
            if lineFrame is not None:
                frames[f"{layer}Lines"].append(lineFrame)
            if pointFrame is not None:
                frames[f"{layer}Points"].append(pointFrame)

    if outFile.exists():
        log.info(f"Replace existing GeoPackage {outFile}")
        outFile.unlink()

    nFeatures = {}
    for layerName, frameList in frames.items():
        if len(frameList) == 0:
            log.warning(f"No features for layer {layerName}, the layer is not written")
            continue
        layerFrame = gpd.GeoDataFrame(pd.concat(frameList, ignore_index=True), crs=crs)
        dataUtils.writeGeoData(layerFrame, outFile, driver="GPKG", layer=layerName)
        nFeatures[layerName] = len(layerFrame)
        log.info(f"Layer {layerName}: {len(layerFrame)} features written to {outFile}")
    return nFeatures


def getDataBoxplots(path, variable, centerOf, rho=200):
    """
    get the thalweg data

    Parameters:
    -----------
    path: pathlib Path
        OutputPath of the FlowPy simulation
    variable: str
        name of output variable that is analysed and plotted (e.g, impressure, travelLengthMax)
    rho: float
        snow density (default: 200) kg/m³

    Returns:
    -----------
    data: numpy array
        maximum value of the parameter varName of all thalwegs
    """

    data = ""

    if "velocity" in variable:
        varName = "velocity"
        variable = variable.replace("velocity", "zdelta")

    elif "impressure" in variable:
        varName = "impressure"
        variable = variable.replace("impressure", "zdelta")
    else:
        varName = f"{variable}"

    if variable == "relArea":
        releaseAreas = getRelAreas(path)
        return releaseAreas

    dataDict = maxParameterOfAllThalwegs(path, variable, centerOf)
    data = np.array(dataDict[variable])
    if "velocity" in varName:
        data = helper.zDelta2velocity(data)

    if "impressure" in varName:
        velo = helper.zDelta2velocity(data)
        data = helper.velocity2pressure(velo, rho)

    return data


def maxParameterOfAllThalwegs(path, variableList, centerOf):
    """
    get thalweg data (maximum per thalweg)

    Parameters:
    -----------
    path: pathlib Path
        Thalweg-Output Path of the FlowPy simulation
    variable: str
        name of thalweg parameter
    centerOf: str
        center of variable

    Returns:
    -----------
    variableValues: list
        maximum values of the parameter variable of all thalwegs
    """
    if type(variableList) == str:
        variableList = [variableList]
    variableValues = {}
    pathPolygons = getPathPolygons(path)
    for variable in variableList:
        variableValues[variable] = []
        variableValues["velocity"] = []
        variableValues["velocityIn"] = []
        for filename in os.listdir(path / "thalwegData"):
            # Check if the filename starts with 'thalweg'
            if filename.startswith(f"extended_thalwegData_{centerOf}"):
                # Construct full file path
                filePath = path / "thalwegData" / filename
                data = np.load(filePath, allow_pickle="TRUE")
                relId = getRelIdFromThalwegFile(filename)
                profileInPath, _ = getProfileInPath(path, data, relId, pathPolygons)
                x = profileInPath["x"]
                y = profileInPath["y"]

                if variable == "alphaIn":
                    alpha = data["alpha"]
                    variableValues[variable].append(alpha)
                elif variable == "zdeltaMaxIn":
                    zDelta = data["zDeltaMax"]
                    variableValues[variable].append(zDelta)
                elif variable == "travelLengthMax":
                    variableValues[variable].append(profileInPath["s"][-1])
                elif "Averaged" in variable:

                    values = data[variable.replace("Averaged", "")]
                    if len(values) > 0:
                        variableValues[variable].append(np.nanmax(values))
                    else:
                        variableValues[variable].append(np.nan)
                elif "zdelta" in variable:
                    maxZdelta = np.nanmax(profileInPath["zdelta"])
                    variableValues[variable].append(maxZdelta)
                elif variable == "test":
                    # TODO: rename test!
                    zDelta = data["zDeltaMax"]
                    velocity = helper.zDelta2velocity(zDelta)
                    variableValues["velocityIn"].append(velocity)

                    zThalweg = data["zdelta"]
                    velThalweg = helper.zDelta2velocity(zThalweg)
                    if len(zThalweg) > 0:
                        variableValues["velocity"].append(np.nanmax(velThalweg))
                    else:
                        variableValues["velocity"].append(np.nan)
                else:
                    outputRasterFile = getRasterFile(path, variable=variable)
                    valuesThalweg = getThalwegValuesFromRaster(outputRasterFile, x, y)
                    if len(valuesThalweg) > 0:
                        valueMax = np.nanmax(valuesThalweg)
                    else:
                        valueMax = np.nan
                    variableValues[variable].append(valueMax)

                    # for plotting averaged values:
                    # variableValues[variable].append(np.nanmax(data[variable]))
    return variableValues


def getInputsDir(pathToOutput):
    """
    get the Inputs directory of an avalanche project

    Parameters
    ----------
    pathToOutput : str or pathlib.Path
        Path to the Outputs directory (or a subdirectory within it) of an
        avalanche project.

    Returns
    -------
    pathlib.Path
        path to the Inputs directory
    """
    parts = pathlib.Path(pathToOutput).parts
    idx = parts.index("Outputs")
    return pathlib.Path(*parts[:idx]) / "Inputs"


def getReleaseAreaFile(pathToInputs):
    """
    get the release area polygon file (shp or geojson) in Inputs/RELJSON

    Parameters
    -------------------
    pathToInputs: pathlib Path
        path to the Inputs directory

    Returns
    ----------
    filePath: pathlib Path or str
        path to the release area file, "" if there is none
    """
    relDir = pathlib.Path(pathToInputs) / "RELJSON"
    filePath = getRasterFile(relDir, variable="", ext="shp")
    if filePath == "":
        filePath = getRasterFile(relDir, variable="", ext="geojson")
    return filePath


def readRelAreaRasters(pathToInputs):
    """
    Read the release-area id raster (Inputs/RELID) and the release-area raster (Inputs/RELArea).

    Parameters
    ----------
    pathToInputs : pathlib.Path
        path to the Inputs directory

    Returns
    -------
    relIdDict: dict
        release area id raster dict (rasterUtils.readRaster)
    relAreaDict: dict
        release area raster dict (rasterUtils.readRaster)
    """
    relIdPath = getRasterFile(pathToInputs / "RELID")
    relAreaPath = getRasterFile(pathToInputs / "RELArea")

    relIdDict = rasterUtils.readRaster(relIdPath)
    relAreaDict = rasterUtils.readRaster(relAreaPath)
    return relIdDict, relAreaDict


def readRelAreaPolygons(pathToInputs):
    """
    Read the release-area polygons (Inputs/RELJSON) and their area: from the attribute praAreaM or area_m,
    if not available computed from the geometry (column "relArea" is added)

    Parameters
    ----------
    pathToInputs : pathlib.Path
        path to the Inputs directory

    Returns
    -------
    polygons: geopandas GeoDataFrame
        release area polygons with the area [m²] in column "relArea"
    """
    filePath = getReleaseAreaFile(pathToInputs)
    if filePath == "":
        message = f"No release area polygon file (shp or geojson) found in {pathToInputs / 'RELJSON'}."
        raise FileNotFoundError(message)
    polygons = gpd.read_file(filePath)
    areaColumn = next((col for col in ("praAreaM", "area_m") if col in polygons.columns), None)
    if areaColumn is not None:
        polygons["relArea"] = pd.to_numeric(polygons[areaColumn], errors="coerce").to_numpy(dtype=float)
    else:
        log.info(f"No area attribute in {filePath}: the release area is computed from the geometry.")
        polygons["relArea"] = polygons.geometry.area.to_numpy(dtype=float)
    return polygons


def getRelAreaInfo(pathToOutput):
    """
    read the areas of the release areas: from the rasters Inputs/RELID and Inputs/RELArea,
    if they are not available from the polygons in Inputs/RELJSON (id: praID)

    Parameters
    ----------
    pathToOutput : str or pathlib.Path
        Path to the Outputs directory (or a subdirectory within it) of an
        avalanche project.

    Returns
    -------
    relAreaInfo: dict
        perId: release area [m²] per release area id
        raster: release area raster dict (None if the polygons are used)
        polygons: release area polygons with column "relArea" (None if the rasters are used)
    """
    pathToInputs = getInputsDir(pathToOutput)
    try:
        relIdDict, relAreaDict = readRelAreaRasters(pathToInputs)
        return {"perId": getRelAreaPerId(relIdDict, relAreaDict), "raster": relAreaDict, "polygons": None}
    except FileNotFoundError:
        log.info("No release area rasters in Inputs/RELID and Inputs/RELArea: release areas are read from "
                 "Inputs/RELJSON.")

    polygons = readRelAreaPolygons(pathToInputs)
    perId = {}
    if "praID" in polygons.columns:
        relIds = pd.to_numeric(polygons["praID"], errors="coerce").to_numpy(dtype=float)
        perId = {int(relId): area for relId, area in zip(relIds, polygons["relArea"]) if np.isfinite(relId)}
    else:
        log.info("No praID attribute in the release area polygons: release areas are located at the thalweg start.")
    return {"perId": perId, "raster": None, "polygons": polygons}


def getRelAreaPerId(relIdDict, relAreaDict):
    """
    get the area of each release area

    Parameters
    ----------
    relIdDict: dict
        release area id raster dict (rasterUtils.readRaster)
    relAreaDict: dict
        release area raster dict (rasterUtils.readRaster)

    Returns
    -------
    relAreaPerId: dict
        release area [m²] per release area id (sorted by id)
    """
    relIdRaster = relIdDict["rasterData"]
    relAreaRaster = relAreaDict["rasterData"]

    relIds, idx = np.unique(relIdRaster[relIdRaster > 0], return_index=True)
    relAreas = relAreaRaster[relIdRaster > 0][idx]
    return dict(zip(np.rint(relIds).astype(np.int64).tolist(), relAreas.tolist()))


def getRelAreas(pathToOutput):
    """
    Read the release-area raster (if not available: the release-area polygons) and return an array
    of all areas of release areas.

    Parameters
    ----------
    pathToOutput : str or pathlib.Path
        Path to the Outputs directory (or a subdirectory within it) of an
        avalanche project.

    Returns
    -------
    relAreas: numpy.ndarray
        One-dimensional array containing the area of each release area.
    """
    relAreaInfo = getRelAreaInfo(pathToOutput)
    if relAreaInfo["raster"] is not None:
        relAreas = np.array(list(relAreaInfo["perId"].values()))
    else:
        relAreas = relAreaInfo["polygons"]["relArea"].to_numpy(dtype=float)

    return relAreas


def getYlabelBoxplot(variable):
    """
    return ylabel

    Parameters:
    --------------
    variable: str
        name of thalweg parameter that is plotted

    Returns:
    --------------
    ylabel: str
        ylabel for plot
    """

    if variable == "velocity":
        ylabel = "Max. Velocity [m/s]"
    elif variable == "impressure":
        ylabel = "Max. Impact pressure [kPa]"
    elif variable == "travelLengthMax":
        ylabel = "Runout length [m]"
    elif variable == "zDelta":
        ylabel = "Max. zDelta [m]"
    elif variable == "flux":
        ylabel = "Flux"
    elif variable == "alphaIn":
        ylabel = "Input Alpha angle [°]"
    elif variable == "velocityMaxIn":
        ylabel = "Input Max. Velocity limit [m/s]"
    elif variable == "zdeltaMaxIn":
        ylabel = "Input Max. Velocity line height limit [m]"
    elif variable == "velocityAveraged":
        ylabel = "Max. Velocity averaged [m/s]"
    elif variable == "zdeltaAveraged":
        ylabel = "Max. Velocity line height averaged [m]"
    elif variable == "impressureAveraged":
        ylabel = "Max. Impact pressure averaged [kPa]"
    elif variable == "travelLengthAveraged":
        ylabel = "Max. Travel length averaged [m]"
    elif variable == "relArea":
        ylabel = "Release area [m²]"
    else:
        message = f"{variable} is not a valid thalweg variable for the statistic boxplot"
        log.error(message)
        raise ValueError(message)
    return ylabel


def logOverallStatistic(dataList, cfgSize, varLabel):
    """
    Computes and logs summary statistics (median, mean, 25th/75th percentile)
    over all data combined from every study area, and optionally logs the
    relative distribution of the data across predefined size classes.

    Parameters:
    -----------
    dataList: list of np.ndarray
        list containing one array of data values per study area. All arrays
        are concatenated into a single array before computing statistics.
    cfgSize: configparser SectionProxy
        configuration section containing the size class boundaries
    varLabel: str or None
        prefix used to look up the size class boundaries in cfgSize
        (e.g. "y" -> "ySize1Max"). If None, the size class distribution
        is skipped and only the overall statistics are logged.
    """
    dataAll = np.concatenate(dataList)

    print(dataAll.shape)

    log.info(f"Median: {np.median(dataAll)}")
    log.info(f"Mean: {np.mean(dataAll)}")
    log.info(f"25% percentile: {np.percentile(dataAll, 25)}")
    log.info(f"75% percentile: {np.percentile(dataAll, 75)}")

    # Distribution in classes
    if varLabel is not None:
        ysize1Max = cfgSize.getint(f"{varLabel}Size1Max")
        ysize2Max = cfgSize.getint(f"{varLabel}Size2Max")
        ysize3Max = cfgSize.getint(f"{varLabel}Size3Max")
        ysize4Max = cfgSize.getint(f"{varLabel}Size4Max")

        dataLen = len(dataAll)
        lenSize0 = np.sum((dataAll == 0))
        lenSize1 = np.sum((dataAll >= 0) & (dataAll < ysize1Max))
        lenSize2 = np.sum((dataAll >= ysize1Max) & (dataAll < ysize2Max))
        lenSize3 = np.sum((dataAll >= ysize2Max) & (dataAll < ysize3Max))
        lenSize4 = np.sum((dataAll >= ysize3Max) & (dataAll < ysize4Max))
        lenSize5 = np.sum((dataAll >= ysize4Max))

        log.info(f"Relative Part in size 1: {lenSize1 / dataLen}")
        log.info(f"Relative Part in size 2: {lenSize2 / dataLen}")
        log.info(f"Relative Part in size 3: {lenSize3 / dataLen}")
        log.info(f"Relative Part in size 4: {lenSize4 / dataLen}")
        log.info(f"Relative Part in size 5: {lenSize5 / dataLen}")
        log.info(f"Relative Part in size 0: {lenSize0 / dataLen}")

        for i, data in enumerate(dataList):
            dataLen = len(data)
            lenSize0 = np.sum((data == 0))
            lenSize1 = np.sum((data >= 0) & (data < ysize1Max))
            lenSize2 = np.sum((data >= ysize1Max) & (data < ysize2Max))
            lenSize3 = np.sum((data >= ysize2Max) & (data < ysize3Max))
            lenSize4 = np.sum((data >= ysize3Max) & (data < ysize4Max))
            lenSize5 = np.sum((data >= ysize4Max))

            log.info(f"Study area {i}, Relative Part in size 1: {lenSize1 / dataLen}")
            log.info(f"Study area {i},Relative Part in size 2: {lenSize2 / dataLen}")
            log.info(f"Study area {i},Relative Part in size 3: {lenSize3 / dataLen}")
            log.info(f"Study area {i},Relative Part in size 4: {lenSize4 / dataLen}")
            log.info(f"Study area {i},Relative Part in size 5: {lenSize5 / dataLen}")
            log.info(f"Study area {i},Relative Part in size 0: {lenSize0 / dataLen}")


def getEffectiveVsInputData(path, centerOf):
    """
    get paired input vs. effective values (runout angle and velocity) for every
    thalweg, so they can be used for a scatter/regression plot

    Parameters
    -----------
    path: pathlib Path
        Thalweg-Output Path of the FlowPy simulation
    centerOf: str
        center of variable

    Returns
    -----------
    data: dict
        contains numpy arrays (one value per thalweg, same order for all keys):
        alphaIn: input alpha angle [°]
        alphaEff: effective runout angle [°]
        velocityIn: input (model parameter) max. velocity [m/s]
        velocityEff: effective max. velocity along the thalweg [m/s]
    """
    data = {"alphaIn": [], "alphaEff": [], "velocityIn": [], "velocityEff": []}

    for filename in os.listdir(path / "thalwegData"):
        if filename.startswith(f"extended_thalwegData_{centerOf}"):
            filePath = path / "thalwegData" / filename
            profile = np.load(filePath, allow_pickle="TRUE")
            profileInPath, indInPath = getProfileInPath(path, profile)

            if indInPath.size == 0 or "zdelta" not in profileInPath:
                continue

            z = profile["z"]
            s = profile["s"]
            zdelta = profile["zdelta"]

            """

            maskNan = np.ones(zdelta.shape, dtype=bool)
            maskNan[indInPath] = False
            zdelta[maskNan] = np.nan
            s[maskNan] = np.nan
            z[maskNan] = np.nan
            """

            # calculate effective runout angle
            angle_rad = np.arctan((np.nanmax(z) - np.nanmin(z)) / (np.nanmax(s) - np.nanmin(s)))
            angle_degrees = np.rad2deg(angle_rad)

            if len(zdelta) == 0 or np.all(np.isnan(zdelta)):
                continue

            angleRad = np.arctan((np.nanmax(z) - np.nanmin(z)) / (np.nanmax(s) - np.nanmin(s)))
            alphaEff = np.rad2deg(angleRad)

            velocityIn = zDelta2velocity(profile["zDeltaMax"])
            velocityEff = zDelta2velocity(np.nanmax(zdelta))

            data["alphaIn"].append(profile["alpha"])
            data["alphaEff"].append(angle_degrees)
            data["velocityIn"].append(velocityIn)
            data["velocityEff"].append(velocityEff)

    for key in data:
        data[key] = np.array(data[key], dtype=float)

    return data
