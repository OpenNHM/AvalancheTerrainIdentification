import numpy as np
import pathlib
import matplotlib.pyplot as plt
import logging
import copy

import modules.mod3Map.regionalThalwegTools as tools
import modules.mod3Map.regionalThalwegPlotTools as plotTools
import modules.mod0Helper.helpFunctions as helper

from avaframe.in3Utils import cfgHandling
from avaframe.in3Utils import fileHandlerUtils as fU
import avaframe.out3Plot.outAIMEC as outAIMEC
from avaframe.in3Utils import cfgUtils
from avaframe.ana3AIMEC import ana3AIMEC
import avaframe.ana5Utils.preparePathGeneral as pathGen
import avaframe.in1Data.getInput as gI
from avaframe.ana5Utils import DFAPathGeneration
import avaframe.in2Trans.rasterUtils as rasterUtils
from avaframe.out3Plot import outCom3Plots

log = logging.getLogger("avaframe.modules.regionalThalwegAnalysis")


def regionalThalwegAnalysisMain(avalanchedir, cfg, simhash="", studyAreaName=None):
    """
    regional thalweg analysis: read the thalweg data, extend the thalwegs and make the thalweg and
    statistic plots (see FLAGS in the configuration)

    Parameters
    -----------
    avalanchedir: str or pathlib Path
        Path to the avalanche directory
    cfg: configparser Object
        contains configuration settings
    simhash: str
        simulation hash of the analysed simulation (if empty: cfg simHash or the only results folder)
    studyAreaName: str or None
        name of the study area (used in the statistic plots)

    Returns
    -----------
    pathDict: dict
        contains the paths (avalancheDir, pathToOutput, savePath), titleVariables and zDeltaType
    """
    avalanchedir = pathlib.Path(avalanchedir)

    cfgDFAPath = cfgUtils.getModuleConfig(
        DFAPathGeneration,
        onlyDefault=cfg["ana5Utils_DFAPathGeneration_override"].getboolean("defaultConfig"),
    )
    # and override with settings from config
    cfgDFAPath, cfg = cfgHandling.applyCfgOverride(cfgDFAPath, cfg, DFAPathGeneration, addModValues=False)

    module = cfg["GENERAL"].get("modName")
    startRow = cfg["GENERAL"].get("startRow")
    startCol = cfg["GENERAL"].get("startCol")
    relId = cfg["GENERAL"].get("relId")
    cfgFlags = cfg["FLAGS"]

    if simhash == "":
        _, simhash = tools.searchResFolder(avalanchedir, module)
        if simhash == "":
            simhash = cfg["GENERAL"].get("simHash")
            if simhash == "":
                message = "If there are multiple results folder, choose the simhash that is analysed."
                log.error(message)
                raise ValueError(message)
    else:
        cfg["GENERAL"]["simHash"] = simhash

    pathToOutput = avalanchedir / "Outputs" / module / "peakFiles" / f"res_{simhash}"
    savePath = avalanchedir / "Outputs" / "regionalThalwegPlot"
    fU.makeADir(savePath)
    pathDict = {"avalancheDir": avalanchedir, "pathToOutput": pathToOutput, "savePath": savePath}
    if studyAreaName is not None:
        pathDict["studyAreaName"] = studyAreaName

    demDict = gI.readDEM(avalanchedir)
    # TODO: Check if flipping DEM is needed!(gI.readDem flips the raster.)
    # demDict["rasterData"] = np.flipud(demDict["rasterData"])

    # check which thalweg is plotted
    if (startRow != "" or startCol != "") and relId != "":
        message = "When choosing one thalweg that is plotted, only select with startcell coordinates or release Id!"
        log.error(message)
        raise ValueError(message)
    if (startRow != "") != (startCol != ""):
        message = "When choosing one thalweg with startcell coordinates, provide both startRow and startCol!"
        log.error(message)
        raise ValueError(message)
    plotAllThalwegs = False
    if startCol != "" and startRow != "":
        startCol = np.int16(startCol)
        startRow = np.int16(startRow)
    elif relId != "":
        relId = np.int32(relId)
    else:
        plotAllThalwegs = True

    centerOf = cfg["GENERAL"].get("centerOfVariable")
    if centerOf == "":
        plotAllCenterOf = True
    else:
        plotAllCenterOf = False

    # type of simulated zDelta along the thalweg (used for zdelta, velocity and impact pressure)
    zDeltaType = cfg["GENERAL"].get("zDeltaThalweg")
    if zDeltaType not in tools.ZDELTA_THALWEG_TYPES:
        message = (
            f"zDeltaThalweg = {zDeltaType} is not valid, choose one of {list(tools.ZDELTA_THALWEG_TYPES)}."
        )
        log.error(message)
        raise ValueError(message)
    log.info(f"Simulated zDelta along the thalweg: {tools.getZDeltaLabel(zDeltaType)}")
    pathDict["zDeltaType"] = zDeltaType

    pathDict["titleVariables"] = {
        "startRow": startRow,
        "startCol": startCol,
        "relId": relId,
        "centerOf": centerOf,
        "simHash": simhash,
    }

    # if True, the extended thalwegs are clipped to their process path before they are saved
    clipToPath = cfg["GENERAL"].getboolean("clipExtendedThalwegToPath", fallback=False)
    pathPolygons = tools.getPathPolygons(pathToOutput) if clipToPath else None

    # read in thalweg data
    if plotAllCenterOf:
        log.info(f"Plot all thalweg data that can be found in {pathToOutput}/ThalwegData.")
        files = sorted(list((pathToOutput / "thalwegData").glob(f"thalwegData_*.pickle")))
        if len(files) == 0:
            message = f"There is no thalweg data in {pathToOutput}/ThalwegData."
            log.error(message)
            raise FileNotFoundError(message)
    elif plotAllThalwegs:
        log.info(
            f"Plot all thalwegs averaged with {centerOf} that can be found in {pathToOutput}/ThalwegData."
        )
        files = sorted(list((pathToOutput / "thalwegData").glob(f"thalwegData_{centerOf}_*.pickle")))
        if len(files) == 0:
            message = f"There is no thalweg data computed with {centerOf} in {pathToOutput}/ThalwegData."
            log.error(message)
            raise FileNotFoundError(message)
    fileDict = {}
    if plotAllThalwegs or plotAllCenterOf:
        for thalwegDataFile in files:
            stem = thalwegDataFile.stem
            nameParts = stem.split("_")
            if len(nameParts) == 4:
                _, centerOf, startRow, startCol = stem.split("_")
                relId = ""
            elif len(nameParts) == 3:
                _, centerOf, relId = stem.split("_")
                startRow = ""
                startCol = ""
            pathDictLoop = copy.deepcopy(pathDict)

            pathDictLoop["titleVariables"]["startRow"] = startRow
            pathDictLoop["titleVariables"]["startCol"] = startCol
            pathDictLoop["titleVariables"]["centerOf"] = centerOf
            pathDictLoop["titleVariables"]["relId"] = relId

            dataThalweg = np.load(thalwegDataFile, allow_pickle="TRUE")

            if "zDelta" in dataThalweg and "zdelta" not in dataThalweg:
                dataThalweg["zdelta"] = dataThalweg["zDelta"]

            _, profileExtended = pathGen.preparePathGeneralMain(dataThalweg, cfgDFAPath, demDict)

            profileExtended = tools.addSimulatedZDeltaToExtended(
                dataThalweg, profileExtended, zDeltaType, pathDict["pathToOutput"]
            )
            profileExtended = tools.cleanExtendedProfile(profileExtended)

            # velocity along the extended thalweg (from zdelta)
            profileExtended["velocity"] = helper.zDelta2velocity(profileExtended["zdelta"])

            if clipToPath:
                relIdClip = tools.getRelIdFromThalwegFile(thalwegDataFile.name)
                profileExtended, _ = tools.getProfileInPath(pathToOutput, profileExtended, relIdClip, pathPolygons)

            fileDict[thalwegDataFile] = {"pathDict": pathDictLoop, "thalwegData": profileExtended,
                                         "thalwegDataAveraged": dataThalweg
                                         }
            tools.saveExtPickle(profileExtended, thalwegDataFile)
    else:
        dataThalweg, thalwegDataFile = tools.readThalwegData(
            pathToOutput / "thalwegData", pathDict["titleVariables"]
        )
        _, profileExtended = pathGen.preparePathGeneralMain(dataThalweg, cfgDFAPath, demDict)

        if "zDelta" in dataThalweg and "zdelta" not in dataThalweg:
            dataThalweg["zdelta"] = dataThalweg["zDelta"]
        profileExtended = tools.addSimulatedZDeltaToExtended(
            dataThalweg, profileExtended, zDeltaType, pathDict["pathToOutput"]
        )
        profileExtended = tools.cleanExtendedProfile(profileExtended)

        # velocity along the extended thalweg (from zdelta)
        profileExtended["velocity"] = helper.zDelta2velocity(profileExtended["zdelta"])

        if clipToPath:
            relIdClip = int(relId) if str(relId) != "" else None
            profileExtended, _ = tools.getProfileInPath(pathToOutput, profileExtended, relIdClip, pathPolygons)

        tools.saveExtPickle(profileExtended, thalwegDataFile)
        fileDict[thalwegDataFile] = {"pathDict": pathDict, "thalwegData": profileExtended,
                                     "thalwegDataAveraged": dataThalweg
                                     }

    if cfgFlags.getboolean("exportThalwegGeopackage"):
        outFileNamePart = tools.getOutFileNamePartly(
            pathDict["titleVariables"], allThalwegs=(plotAllThalwegs or plotAllCenterOf)
        )
        outFile = savePath / f"thalwegs_{outFileNamePart}.gpkg"
        tools.exportThalwegsToGeopackage(fileDict, demDict["header"]["crs"], outFile)

    # make plots for every thalweg
    if (
        cfgFlags.getboolean("plotThalweg2D")
        or cfgFlags.getboolean("plotThalwegAltitude")
        or cfgFlags.getboolean("plotThalwegLocation")
    ):
        for fileName in fileDict.keys():
            profileExtended = fileDict[fileName]["thalwegData"]
            pathDictThalweg = fileDict[fileName]["pathDict"]

            if cfgFlags.getboolean("plotThalweg2D"):
                plotThalweg2D(pathDictThalweg, cfg, profileExtended)
            if cfgFlags.getboolean("plotThalwegAltitude"):
                plotDFAThalwegAltitude(pathDictThalweg, profileExtended)
            if cfgFlags.getboolean("plotThalwegLocation"):
                plotDFAGenerationLocation(
                    cfg, pathDictThalweg, profileExtended, rasterVariable="fpTravelAngleMax"
                )

    # plots of all thalwegs: separately for every center of variable
    centerOfList = sorted(
        {fileDict[fileName]["pathDict"]["titleVariables"]["centerOf"] for fileName in fileDict}
    )
    centerOfCfg = cfg["GENERAL"]["centerOfVariable"]
    for centerOfPlot in centerOfList:
        pathDictCenterOf = copy.deepcopy(pathDict)
        pathDictCenterOf["titleVariables"]["centerOf"] = centerOfPlot
        # the statistic plots read the center of variable from the configuration
        cfg["GENERAL"]["centerOfVariable"] = centerOfPlot
        if cfgFlags.getboolean("plotAllThalwegLocations"):
            plotThalweg2D(pathDictCenterOf, cfg, None, onlyField=True)
        if cfgFlags.getboolean("plotStatisticBoxplot"):
            plotTools.plotBoxplot(pathDictCenterOf, cfg)
        if cfgFlags.getboolean("plotStatisticRegression", fallback=False):
            plotTools.plotEffectiveVsInputScatter(pathDictCenterOf, cfg)
    cfg["GENERAL"]["centerOfVariable"] = centerOfCfg

    return pathDict


def plotThalweg2D(pathDict, cfg, dataThalweg, onlyField=False):
    """
    saves 2D thalweg plot:
    top panel: position of the thalweg in the field
    bottom panel: 2 dimensional representation

    Parameters
    ------------
    pathDict: dict
        contains the simulation paths
    cfg: configparser Object
        contains configuration settings
    dataThalweg: dict or None
        extended thalweg data of the highlighted thalweg (None: no thalweg is highlighted, only with onlyField)
    onlyField: bool
        if True: only the field with thalweg locations is plotted

    """
    thalwegPra = cfg["GENERAL"].getboolean("thalwegPra")
    rho = cfg["GENERAL"].getfloat("rho")
    savePath = pathDict["savePath"]
    pathToOutput = pathDict["pathToOutput"]
    centerOf = pathDict["titleVariables"]["centerOf"]

    # read the rasters needed for the size classes of the release areas and runouts (once for all thalwegs)
    relAreaInfo = None
    if cfg["FLAGS"].getboolean("colorReleaseAreaBySize", fallback=False):
        try:
            # rasters Inputs/RELID and Inputs/RELArea, if not available polygons in Inputs/RELJSON
            relAreaInfo = tools.getRelAreaInfo(pathToOutput)
        except FileNotFoundError as e:
            log.warning(f"{e} The release areas are not colored by their size.")
    colorRunoutBySize = cfg["FLAGS"].getboolean("colorRunoutBySize", fallback=False)
    # process path of each thalweg for the runout length: path polygon of its release area
    pathPolygons = tools.getPathPolygons(pathToOutput) if colorRunoutBySize else None

    if thalwegPra:
        folder = pathlib.Path(pathToOutput / "thalwegData")
        # choose if we represent the thalweg that is averaged or extended
        if cfg["GENERAL"].getboolean("2DExtendedThalwegs"):
            files = list(folder.glob(f"extended_thalwegData_{centerOf}*"))
        else:
            files = list(folder.glob(f"thalwegData_{centerOf}*"))
        # (thalweg data, release area id, thalweg file)
        thalwegs = (
            (np.load(f, allow_pickle="TRUE"), tools.getRelIdFromThalwegFile(f.name), f) for f in files
        )
    elif dataThalweg is not None:
        # only the thalweg itself
        relId = pathDict["titleVariables"]["relId"]
        relId = int(relId) if str(relId) != "" else None
        thalwegs = [(dataThalweg, relId, None)]
    else:
        thalwegs = []

    x = []
    y = []
    pMax = []
    relArea = [] if relAreaInfo is not None else None
    runoutLength = [] if colorRunoutBySize else None
    for data, relId, thalwegFile in thalwegs:
        x.append(np.array(data["x"]))
        y.append(np.array(data["y"]))
        pMax.append(tools.getMaxImpactPressureThalweg(data, rho))
        if relArea is not None:
            relArea.append(tools.getRelAreaThalweg(data, relId, relAreaInfo))
        if runoutLength is not None:
            # runout length is derived from the extended thalweg (as in the statistic boxplots)
            dataExtended = data if thalwegFile is None else tools.loadExtendedThalweg(thalwegFile, data)
            runoutLength.append(
                tools.getRunoutLengthThalweg(pathToOutput, dataExtended, relId, pathPolygons)
            )

    # PLOT
    if onlyField:
        fig, ax = plt.subplots(figsize=(10, 8))
        fig, ax = plotTools.makeFieldPlot(
            ax, fig, cfg, pathDict, x, y, dataThalweg, pMax, relArea, runoutLength
        )
    else:
        fig, axs = plt.subplots(2, 1)

        fig.set_figheight(10)
        fig.tight_layout(pad=3.0)
        fig.set_figwidth(8)

        fig, axs[0] = plotTools.makeFieldPlot(
            axs[0], fig, cfg, pathDict, x, y, dataThalweg, pMax, relArea, runoutLength
        )
        axs[1] = plotTools.makeThalwegPlot(
            axs[1], dataThalweg, pathDict, colorPra=cfg["GENERAL"].get("colorPra")
        )

    outFileNamePart = tools.getOutFileNamePartly(pathDict["titleVariables"], allThalwegs=onlyField)
    if not onlyField:
        # the thalweg panel shows the simulated zDelta
        outFileNamePart = f"{outFileNamePart}_{tools.getZDeltaFileSuffix(pathDict['zDeltaType'])}"
    outFileName = f"Thalweg2D_{outFileNamePart}.png"
    fig.savefig(savePath / outFileName)
    plt.close(fig)
    log.info(f"saved plot: {(savePath / outFileName)}")


def plotDFAGenerationLocation(cfg, pathDict, profile, rasterVariable="fpTravelAngleMax"):
    savePath = pathDict["savePath"]
    colorPra = cfg["GENERAL"].get("colorPra")
    # TODO: putplotLim into cfg
    plotLim = 100

    if rasterVariable == "velocityMax":
        rasterFileVariable = "zdelta"
    else:
        rasterFileVariable = rasterVariable

    file = tools.getRasterFile(pathDict["pathToOutput"], variable=rasterFileVariable)
    rasterDict = rasterUtils.readRaster(file)
    raster = rasterDict["rasterData"]
    raster = np.where(raster > 0, raster, 0)
    if rasterVariable == "velocityMax":
        raster = helper.zDelta2velocity(raster)

    dem = gI.readDEM(pathDict["avalancheDir"])

    fig, ax1 = plt.subplots(figsize=(8, 15))  # figsize=(12, 9))  # , dpi=150)
    ax1 = outCom3Plots.avalancheThalwegPlot(ax1, raster, dem, profile, cmapHS="gray")
    ax1.legend()

    plotTools.addReleaseAreaToPlot(ax1, pathDict, f"#{colorPra}", linewidth=2)

    # set plot limits depending on thalweg
    plt.xlim((np.min(profile["x"]) - plotLim, np.max(profile["x"]) + plotLim))
    plt.ylim((np.min(profile["y"]) - plotLim, np.max(profile["y"]) + plotLim))

    outFileNamePart = tools.getOutFileNamePartly(pathDict["titleVariables"])
    outFileName = f"DFA_thalwegLocation_{outFileNamePart}.png"

    fig.savefig(savePath / outFileName)
    plt.close(fig)
    log.info(f"saved plot: {(savePath / outFileName)}")


def plotDFAThalwegAltitude(pathDict, dataThalweg):
    """
    plot the AIMEC thalweg-altitude plot

    Parameters
    """
    dataThalweg["indStartOfRunout"] = 0
    dataThalweg["startOfRunoutAreaAngle"] = False

    velocityThalweg = helper.zDelta2velocity(dataThalweg["zdelta"])

    file = tools.getRasterFile(pathDict["pathToOutput"], variable="flux")
    flux = tools.getThalwegValuesFromRaster(file, dataThalweg["x"], dataThalweg["y"])
    pftCrossMax = flux * 10
    # pftCrossMax = np.ones_like(velocityThalweg) * 10

    cfg = cfgUtils.getModuleConfig(ana3AIMEC)
    cfgPlots = cfg["PLOTS"]

    simName = str(pathDict["avalancheDir"]).split("/")[-1]

    outFileNamePart = tools.getOutFileNamePartly(pathDict["titleVariables"])
    outFileNamePart = f"{outFileNamePart}_{tools.getZDeltaFileSuffix(pathDict['zDeltaType'])}"
    pathDict["projectName"] = outFileNamePart
    pathDict["pathResult"] = str(pathDict["savePath"])
    # TODO: we could divide the function outAIMEC.plotVelThAlongThalweg to enable modifications, e.g. the pft representation
    try:
        outAIMEC.plotVelThAlongThalweg(
            pathDict, dataThalweg, pftCrossMax, velocityThalweg, cfgPlots, simName
        )
    except (AssertionError, ValueError) as error:
        # e.g. very short thalwegs or a velocity below the AIMEC velocity threshold
        log.warning(f"No thalweg altitude plot for {outFileNamePart}: {error}")
    plt.close("all")
