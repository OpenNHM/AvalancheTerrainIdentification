"""
Plotting functions for regional thalweg plots
"""

import numpy as np
import logging
import pathlib
from cmcrameri import cm as cmapCrameri
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap, LinearSegmentedColormap, Normalize, to_rgb
from matplotlib.cm import ScalarMappable
from matplotlib.ticker import MaxNLocator
import matplotlib.patheffects as pe
from matplotlib.patches import Patch
from matplotlib.lines import Line2D
from matplotlib.ticker import MultipleLocator
import geopandas as gpd

import modules.mod3Map.regionalThalwegTools as tools
import modules.mod0Helper.helpFunctions as helper
import avaframe.in2Trans.rasterUtils as rasterUtils
import avaframe.in1Data.getInput as gI
import avaframe.out3Plot.plotUtils as pU

# create local logger
log = logging.getLogger("avaframe.modules.regionalThalwegPlotTools")


def plotField(ax, fig, pathDict, variable, cfgGeneral=None):
    """plots hillshade of the DEM and the output raster of the simulation zoomed in to the simulation extent

    Parameters:
    -----------
    ax: matplotlib axis
        axis in which the hillshade and output raster is plotted
    fig: matplotlib figure
        figure to that the plot belongs to
    pathDict: dict
        contains simulation paths
    variable: str
        output variable that is plotted (of whole simulation)
    cfgGeneral: configparser SectionProxy, optional
        GENERAL section with the colors an transparency values for plotting

    Returns:
    -----------
    ax: matplotlib axis
        axis containing hillshade and output raster of simulation
    """
    cfgGeneral = cfgGeneral if cfgGeneral is not None else {}
    colorAffectedArea = "#" + cfgGeneral.get("colorAffectedArea", "1F5FBF")
    colorRelIdCount = "#" + cfgGeneral.get("colorRelIdCount", "08306B")
    alphaRelIdCount = (
        float(cfgGeneral.get("alphaRelIdCountMin", 0.2)),
        float(cfgGeneral.get("alphaRelIdCountMax", 1.0)),
    )
    demDict = gI.readDEM(pathDict["avalancheDir"])
    dem = demDict["rasterData"]
    header = demDict["header"]
    cellSize = header["cellsize"]
    clabel = {
        "zdelta": "max. zDelta (m)",
        "fpTravelAngle": "Max. travel angle (°)",
        "travelLength": "Max. travel length (m)",
        "velocityMax": "Max. velocity (m/s)",
        "relIdCount": "Number of overlapping paths",
        "flux": "Max. flux",
        "": "",
    }
    # name of the result raster (file name ending) of the plotted variable
    rasterNames = {
        "zdelta": "zdelta",
        "fpTravelAngle": "fpTravelAngleMax",
        "travelLength": "travelLengthMax",
        "velocityMax": "zdelta",
        "flux": "flux",
        "relIdCount": "relIdCount",
    }
    # variables without colorbar (affected area in one color, path polygons are added in makeFieldPlot)
    noColorbarVariables = ["affectedArea", "pathPolygons"]
    # also accept the raster names directly
    variable = {"fpTravelAngleMax": "fpTravelAngle", "travelLengthMax": "travelLength"}.get(
        variable, variable
    )
    if variable not in clabel and variable not in noColorbarVariables:
        message = f"plotVariable = {variable} is not valid, choose one of {list(clabel) + noColorbarVariables}."
        log.error(message)
        raise ValueError(message)
    if variable == "relIdCount":
        # number of release areas reaching each cell; if not available: plot the affected area
        try:
            tools.getRasterFile(pathDict["pathToOutput"], variable="relIdCount")
        except FileNotFoundError:
            log.warning("No relIdCount raster found: the affected area is plotted instead.")
            variable = "affectedArea"
    variableOut = rasterNames.get(variable, "")
    if variable == "":
        raster = np.zeros_like(dem)
        raster[:] = np.nan
    else:
        if variable in ["affectedArea", "pathPolygons"]:
            # affected area: all cells that are reached by the simulation
            # (pathPolygons: only used for the plot extent, the polygons are added in makeFieldPlot)
            file = tools.getFluxRasterFile(pathDict["pathToOutput"])
        else:
            file = tools.getRasterFile(pathDict["pathToOutput"], variable=variableOut)
        rasterDict = rasterUtils.readRaster(file)
        raster = rasterDict["rasterData"]
    if variable == "velocityMax":
        raster = helper.zDelta2velocity(raster)
    elif variable in ["affectedArea", "pathPolygons"]:
        raster = np.where(raster > 0, 1.0, 0.0)

    # rasterPraDict = rasterUtils.readRaster(praPath)
    # rasterPra = rasterPraDict["rasterData"]

    rowsMin, rowsMax, colsMin, colsMax = pU.constrainPlotsToData(raster, header["cellsize"], buffer=150)
    rowsMin = int(rowsMin)
    rowsMax = int(rowsMax)
    colsMin = int(colsMin)
    colsMax = int(colsMax)
    dataConstrained = raster[rowsMin : rowsMax + 1, colsMin : colsMax + 1]
    demConstrained = dem[rowsMin : rowsMax + 1, colsMin : colsMax + 1]
    # praConstrained = rasterPra[rowsMin : rowsMax + 1, colsMin : colsMax + 1]

    data = np.ma.masked_where(dataConstrained == 0.0, dataConstrained)
    dataConstrained = np.ma.masked_where(dataConstrained == 0.0, dataConstrained)

    # set 0 and smaller to np.nan
    # praConstrained = np.where(praConstrained > 0, 1.0, np.nan)

    # Set extent of peak file
    ny = data.shape[0]
    nx = data.shape[1]
    Ly = ny * cellSize
    Lx = nx * cellSize

    extentCellCenters, extentCellCorners, rowsMinPlot, rowsMaxPlot, colsMinPlot, colsMaxPlot = (
        pU.createExtent(rowsMin, rowsMax, colsMin, colsMax, header)
    )

    _, _ = pU.addHillShadeContours(ax, demConstrained, cellSize, extentCellCenters)

    extent = extentCellCenters
    extentPlot = [
        extent[0] - 0.5 * cellSize,
        extent[1] + 0.5 * cellSize,
        extent[2] - 0.5 * cellSize,
        extent[3] + 0.5 * cellSize,
    ]

    CS = ax.contour(
        demConstrained, levels=np.arange(0, 3500, 100), extent=extentPlot, colors="dimgrey", linewidths=0.5
    )
    ax.clabel(CS, CS.levels[::2], inline=True, fontsize=9)
    # dataOneColor = np.where(dataConstrained > 0.0, np.amax(data)*0.25, np.nan)
    colorsS = ["#FFCEF4", "#FFA7A8", "#C19A1B", "#578B21", "#007054", "#004960", "#201158"]
    if variable == "affectedArea":
        # affected area in one color (no colorbar, but a legend entry)
        ax.imshow(
            dataConstrained,
            cmap=ListedColormap([colorAffectedArea]),
            extent=extentCellCorners,
            origin="lower",
            aspect="equal",
            zorder=4,
            alpha=0.5,
        )
        ax.fill([], [], color=colorAffectedArea, alpha=0.5, label="Affected area")
    elif variable == "pathPolygons":
        # no raster: the path polygons are added in makeFieldPlot (addRelIdPolygonsToPlot)
        pass
    elif variable == "relIdCount":
        # one color, only the transparency varies (continuously): transparent for low counts, opaque for high counts
        rgb = to_rgb(colorRelIdCount)
        cmapS = LinearSegmentedColormap.from_list(
            "relIdCountAlpha", [(*rgb, alphaRelIdCount[0]), (*rgb, alphaRelIdCount[1])]
        )
        countMin = int(np.nanmin(dataConstrained))
        countMax = int(np.nanmax(dataConstrained))
        norm = Normalize(vmin=countMin, vmax=max(countMax, countMin + 1), clip=True)
        f = ax.imshow(
            dataConstrained,
            cmap=cmapS,
            norm=norm,
            extent=extentCellCorners,
            origin="lower",
            aspect="equal",
            zorder=4,
        )
        cbar = fig.colorbar(f, ax=ax, label=clabel[variable], shrink=0.5, aspect=25, pad=0.02)
        # integer ticks (counts)
        cbar.locator = MaxNLocator(integer=True)
        cbar.update_ticks()
    elif variable != "":
        cmapS = cmapCrameri.batlow.reversed()
        levels = 7
        bounds = np.round(
            np.linspace(np.nanmin(dataConstrained), np.nanmax(dataConstrained), levels + 1)
        )  # Define boundaries
        norm = BoundaryNorm(bounds, ncolors=cmapS.N, clip=True)  # Create a norm based on the boundaries
        f = ax.imshow(
            dataConstrained,
            cmap=cmapS,
            norm=norm,
            extent=extentCellCorners,
            origin="lower",
            aspect="equal",
            zorder=4,
            alpha=0.5,
        )
        fig.colorbar(f, ax=ax, label=clabel[variable], shrink=0.5, aspect=25, pad=0.02)

    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")

    ax.set_xticks(ax.get_xticks()[::3])
    ax.set_yticks(ax.get_yticks()[::3])

    # Shift tick labels closer to the axes (reduce padding)
    ax.tick_params(axis="x", pad=1.5)
    ax.tick_params(axis="y", pad=1.5)

    return ax


def makeFieldPlot(
    ax, fig, cfg, pathDict, xThalweg, yThalweg, dataThalweg, pMaxThalweg=None, relAreaThalweg=None,
    runoutLengthThalweg=None
):
    """make a raster plot for FlowPy output

    Parameters
    -----------
    ax: matplotlib axis
        Axis for the plot
    fig: matplotlib figure
        Figure for the plot
    cfg: configparser
        settings
    pathDict: dict
        contains simulation paths
    xThalweg: numpy array
        x coordinates of all thalwegs
    yThalweg: numpy array
        y coordinates of all thalwegs
    dataThalweg: dict or None
        profile of thalweg that is highlighted here (None: no thalweg is highlighted)
    pMaxThalweg: list, optional
        maximum impact pressure [kPa] of each thalweg (same order as xThalweg)
    relAreaThalweg: list, optional
        release area [m²] of each thalweg (same order as xThalweg)
    runoutLengthThalweg: list, optional
        runout length [m] of each thalweg (same order as xThalweg)

    Returns
    -----------
    fig: matplotlib figure
        Figure containing the plot
    ax: matplotlib axis
        Axis containing the plot
    """
    colorThalweg = "m"
    variable = cfg["GENERAL"].get("plotVariable")
    thalwegPra = cfg["GENERAL"].getboolean("thalwegPra")
    centerOf = pathDict["titleVariables"]["centerOf"]
    colorPra = cfg["GENERAL"].get("colorPra")

    cfgFlags = cfg["FLAGS"]
    cfgSize = cfg["SIZECLASS"]
    colorByDestSize = cfgFlags.getboolean("colorThalwegByDestructiveSize", fallback=False)
    colorPraBySize = cfgFlags.getboolean("colorReleaseAreaBySize", fallback=False)
    colorRunoutBySize = cfgFlags.getboolean("colorRunoutBySize", fallback=False)
    # transparency of the thalweg lines colored by destructive size
    alphaThalweg = 0.7

    if variable == "pathPolygons" and tools.getPathPolygons(pathDict["pathToOutput"]) is None:
        log.warning("No relIdPolygon output (*_pathPolygons.geojson) found: the affected area is plotted instead.")
        variable = "affectedArea"
    ax = plotField(ax, fig, pathDict, variable, cfg["GENERAL"])
    # labels for the (shared) size class colorbar
    sizeColorbarLabels = []
    # ax.scatter(xThalweg, yThalweg, c="r", s=0.3, zorder=5, label=f"thalweg {centerOf}")
    # ax.scatter(xThalweg[0], yThalweg[0], c="b", s=2.0, zorder=6, label="startcell")
    if pMaxThalweg is not None:
        pMaxThalweg = np.asarray(pMaxThalweg, dtype=float)
    if colorByDestSize and pMaxThalweg is not None and np.any(np.isfinite(pMaxThalweg)):
        # color each thalweg by its destructive size (derived from the max. impact pressure),
        # with the same size classes and colors as in the statistic boxplots;
        # thalwegs without a valid pressure are grey dashed
        sizeThalweg = tools.getSizeClass(pMaxThalweg, cfgSize, "impressure")
        colorsSize = getSizeColors(cfgSize)
        for x, y, size in zip(xThalweg, yThalweg, sizeThalweg):
            if np.isfinite(size):
                ax.plot(x, y, "-", c=colorsSize[int(size) - 1], linewidth=1.5, alpha=alphaThalweg, zorder=5)
            else:
                ax.plot(x, y, "--", c="darkgrey", linewidth=1.0, zorder=5)
        sizeColorbarLabels.append("Thalweg: destructive size")
        if ax.get_legend_handles_labels()[0]:
            ax.legend()
    else:
        for i, (x, y) in enumerate(zip(xThalweg, yThalweg)):
            # all thalwegs are only plotted when in cfg: relId is empty
            ax.plot(x, y, "-", c="k", linewidth=1, zorder=5, label=f"Thalweg" if i == 0 else None)
        if dataThalweg is not None:
            ax.plot(dataThalweg["x"], dataThalweg["y"], "-", c=colorThalweg, zorder=6)
        if ax.get_legend_handles_labels()[0]:
            ax.legend()

    if variable == "pathPolygons":
        # if only one thalweg is shown (thalwegPra = False), only the polygon of its release area
        relId = pathDict["titleVariables"].get("relId", "")
        relId = int(relId) if (not thalwegPra and str(relId) != "") else None
        ax = addRelIdPolygonsToPlot(ax, pathDict, cfg["GENERAL"], relId=relId)

    if thalwegPra:
        ax = addReleaseAreaToPlot(ax, pathDict, colorPra=f"#{colorPra}", linewidth=0.7)

    # square at the start of each thalweg: dimension size (release area)
    if colorPraBySize and relAreaThalweg is not None:
        if addSizeMarkers(ax, cfgSize, xThalweg, yThalweg, relAreaThalweg, "relArea", atStart=True, marker="s"):
            sizeColorbarLabels.append("■ Release area: dimension size")
    # dot at the end of each thalweg: runout size (runout length)
    if colorRunoutBySize and runoutLengthThalweg is not None:
        if addSizeMarkers(
            ax, cfgSize, xThalweg, yThalweg, runoutLengthThalweg, "travelLength", atStart=False, marker="o"
        ):
            sizeColorbarLabels.append("● Runout: runout size")

    # one colorbar for the size classes (same classes 1 - 5 and colors for thalwegs, release areas and runouts)
    if sizeColorbarLabels:
        addSizeColorbar(fig, ax, cfgSize, "\n".join(sizeColorbarLabels))
    return fig, ax


def getSizeColors(cfgSize):
    """
    get the colors of the size classes 1 - 5

    Parameters
    -----------
    cfgSize: configparser SectionProxy
        SIZECLASS section containing the colors colorSize1 ... colorSize5

    Returns
    -----------
    list
        colors (hex strings) of the size classes 1 - 5
    """
    return ["#" + cfgSize[f"colorSize{i}"] for i in range(1, 6)]


def addSizeMarkers(ax, cfgSize, xThalweg, yThalweg, values, varLabel, atStart=True, marker="s", markerSize=20):
    """
    add a marker at the start or end of each thalweg, colored by the size class of a value per thalweg
    (same size classes and colors as in the statistic boxplots); markers without a valid size are grey

    Parameters
    -----------
    ax: matplotlib axis
        axis the markers are added to
    cfgSize: configparser SectionProxy
        SIZECLASS section containing the size class boundaries and colors
    xThalweg, yThalweg: list of numpy arrays
        x and y coordinates of all thalwegs
    values: list
        value per thalweg that is classified (e.g. release area [m²], runout length [m])
    varLabel: str
        prefix of the size class boundaries in cfgSize (e.g. "relArea", "travelLength")
    atStart: bool
        if True the marker is placed at the start of the thalweg, otherwise at its end
    marker: str
        matplotlib marker
    markerSize: float
        marker size (points²)

    Returns
    -----------
    bool
        True if markers with a valid size class are added
    """
    sizeClass = tools.getSizeClass(values, cfgSize, varLabel)
    if not np.any(np.isfinite(sizeClass)):
        log.warning(f"No valid values for the {varLabel} size classes: no size markers are plotted.")
        return False
    colorsSize = getSizeColors(cfgSize)
    ind = 0 if atStart else -1
    xPoints, yPoints, colors = [], [], []
    for x, y, size in zip(xThalweg, yThalweg, sizeClass):
        x = np.atleast_1d(x)
        y = np.atleast_1d(y)
        if len(x) == 0:
            continue
        xPoints.append(x[ind])
        yPoints.append(y[ind])
        colors.append(colorsSize[int(size) - 1] if np.isfinite(size) else "darkgrey")
    ax.scatter(xPoints, yPoints, c=colors, marker=marker, s=markerSize, edgecolors="k", linewidths=0.3, zorder=11)
    return True


def addSizeColorbar(fig, ax, cfgSize, label):
    """
    add a discrete colorbar for the size classes 1 - 5

    Parameters
    -----------
    fig: matplotlib figure
        figure the colorbar is added to
    ax: matplotlib axis
        axis the colorbar belongs to
    cfgSize: configparser SectionProxy
        SIZECLASS section containing the colors
    label: str
        label of the colorbar
    """
    cmapSize = ListedColormap(getSizeColors(cfgSize))
    normSize = BoundaryNorm(np.arange(0.5, 6.5), cmapSize.N)
    sm = ScalarMappable(norm=normSize, cmap=cmapSize)
    fig.colorbar(sm, ax=ax, ticks=np.arange(1, 6), label=label, shrink=0.5, aspect=25, pad=0.02)


def makeThalwegPlot(ax, dataThalweg, pathDict, colorPra=""):
    """make a 2D thalweg plot for FlowPy output

    Parameters
    -----------
    ax: matplotlib axis
        Axis for the plot
    dataThalweg: dict
        contains thalweg data:
        s or travelLength (np.array): travel length along thalweg
        z or altitude (np.array): altitude along thalweg
        zDelta (np.array): velocity altitude along thalweg
        alpha (float or int): input parameter of the simulation: alpha angle
        exp (float or int): input parameter of the simulation: exponent
        zDeltaMaxInput (float or int): input parameter of the simulation: zDelta Maximum threshold
    pathDict: dict
        contains paths
    centerOf: str
        which center of is used (possible: '' (default),'CoE', 'CoZd', 'CoF')

    Returns
    -----------
    ax: matplotlib axis
        Axis containing the thalweg plot
    """
    z = np.array(dataThalweg["z"])
    s = np.array(dataThalweg["s"])
    zdelta = np.array(dataThalweg["zdelta"], dtype=float)
    sExtended = np.array(dataThalweg["s"])
    zExtended = np.array(dataThalweg["z"])
    indStart = dataThalweg["indStartMassAverage"]
    indEnd = dataThalweg["indEndMassAverage"]

    # process path: polygon of the release area (if available), otherwise cells with flux > 0
    titleRelId = pathDict["titleVariables"]["relId"]
    relId = int(titleRelId) if str(titleRelId) != "" else None
    pathPolygons = tools.getPathPolygons(pathDict["pathToOutput"]) if relId is not None else None
    _, indInPath = tools.getProfileInPath(pathDict["pathToOutput"], dataThalweg, relId, pathPolygons)
    if indInPath.size == 0:
        log.warning(
            "No point of the thalweg is within the process path, the thalweg profile is not plotted."
        )
        ax.text(
            0.5, 0.5, "thalweg not within the process path", ha="center", va="center", transform=ax.transAxes
        )
        return ax

    maskNan = np.ones(zdelta.shape, dtype=bool)
    maskNan[indInPath] = False
    zdelta[maskNan] = np.nan
    s[maskNan] = np.nan
    z[maskNan] = np.nan

    # FlowPy input parameter
    alpha = dataThalweg.get("alpha", None)

    # location of the max. zDelta along the extended thalweg
    s_max = s[zdelta == np.nanmax(zdelta)]
    z_max = z[zdelta == np.nanmax(zdelta)]
    zdelta_max = zdelta[zdelta == np.nanmax(zdelta)]
    # effective max. zDelta along the averaged thalweg (same value as in the statistic plots)
    zdeltaEffMax = dataThalweg.get("zdeltaEffMax", zdelta_max[0])

    # effective runout angle (as alphaEff in the statistic plots): from the first to the last point of
    # the extended thalweg within the process path (same section as travelLengthMax)
    indA = indInPath[0]
    indB = indInPath[-1]
    angle_degrees = tools.computeRunoutAngle(zExtended[indA : indB + 1], sExtended[indA : indB + 1])
    ds = sExtended[indB] - sExtended[indA]
    dz = zExtended[indA] - zExtended[indB]

    if alpha is not None:
        dh = ds * np.tan(np.deg2rad(alpha))
        ax.hlines(
            zExtended[indA] - dh,
            sExtended[indA] + ds * 0.85,
            sExtended[indA] + ds,
            colors="k",
            linestyles="dotted",
            linewidths=0.7,
        )

    # dummy for legend group
    (dummyGeom,) = ax.plot(np.nan, np.nan, linestyle="none", label="Thalweg geometry")
    # ax.plot(sExtended, zExtended, c="gray", linestyle="-", label="z")
    (thalwegTop,) = ax.plot(
        sExtended[: indStart + 1],
        zExtended[: indStart + 1],
        "-y.",
        label="z: top extension",
        lw=2,
        path_effects=[pe.Stroke(linewidth=3, foreground="b"), pe.Normal()],
    )
    (thalwegBot,) = ax.plot(
        sExtended[indEnd:],
        zExtended[indEnd:],
        "-y.",
        label="z: bottom extension",
        lw=2,
        path_effects=[pe.Stroke(linewidth=3, foreground="g"), pe.Normal()],
    )
    (thalweg,) = ax.plot(
        sExtended[indStart : indEnd + 1],
        zExtended[indStart : indEnd + 1],
        "-y.",
        label="z",
        lw=2,
        path_effects=[pe.Stroke(linewidth=3, foreground="k"), pe.Normal()],
    )
    l = ax.legend(handles=[dummyGeom, thalweg, thalwegTop, thalwegBot], loc="upper center")
    ax.add_artist(l)
    # dummy for legend group
    inputHandles = []
    if alpha is not None:
        (p1,) = ax.plot(np.nan, np.nan, linestyle="none", label="Model input\nparameter")
        (p2,) = ax.plot(
            [sExtended[indA], sExtended[indA] + ds],
            [zExtended[indA], zExtended[indA] - dh],
            "k--",
            linewidth=0.7,
            label=rf"""$\alpha_{{input}}$ = {np.round(alpha, 1)}°""",
        )
        inputHandles = [p1, p2]
    # dummy for legend group
    (p3,) = ax.plot(np.nan, np.nan, linestyle="none", label="Model results &\nderived metrics")
    zDeltaType = dataThalweg.get("zdeltaType", None)
    zDeltaTypeLabel = f" ({tools.getZDeltaLabel(zDeltaType)})" if zDeltaType is not None else ""
    (p4,) = ax.plot(s, [d + z for d, z in zip(z, zdelta)], "r", lw=2, label=f"$z^{{vel}}${zDeltaTypeLabel}")
    if colorPra != "":
        ax.scatter(
            s[indInPath[0]],
            z[indInPath[0]],
            s=30,
            zorder=10,
            color=f"#{colorPra}",
        )

    p5 = ax.vlines(
        s_max[0],
        z_max[0],
        z_max[0] + zdelta_max[0],
        label="$v_{max}$ = " + str(np.round(helper.zDelta2velocity(zdeltaEffMax), 1)) + " m/s",
    )
    (p6,) = ax.plot(
        [sExtended[indA], sExtended[indB]],
        [zExtended[indA], zExtended[indB]],
        color="k",
        linestyle="--",
        linewidth=1.1,
        label=rf"""$\alpha_{{eff}}$ = {np.round(angle_degrees, 1)}°""",
        zorder=20,
    )

    (p7,) = ax.plot(
        [sExtended[indA], sExtended[indB]],
        [zExtended[indB]] * 2,
        color="grey",
        linewidth=1,
        linestyle="--",
        label=rf"""$\Delta$s = {np.round(ds, 1)} m""",
    )
    p8 = ax.vlines(
        x=sExtended[indA],
        ymin=zExtended[indB],
        ymax=zExtended[indA],
        color="silver",
        linestyle="--",
        linewidth=1,
        label=(rf"$\Delta z = {np.round(dz, 1)}$ m"),
    )

    ax.set(xlabel="Horizontal distance (m)")
    ax.set(ylabel="Elevation (m)")
    ax.legend(handles=inputHandles + [p3, p4, p5, p6, p7, p8], loc="upper right")  # , bbox_to_anchor=(1, 1))

    return ax


def plotBoxplot(pathDictList, cfg, title="", comparisonSavePath=None):
    """
    shows and potentially saves Violinplot and Boxplot for one or several study areas,
    one figure per statistic variable (statisticVariable, several variables separated by |,
    e.g. travelLengthMax|uMaxEffRatio)

    Parameters:
    -----------
    pathDictList: dict or list of dict
        one pathDict (single study area) or a list of pathDicts (see plotBoxplotVariable)
    cfg: configparser Object
        contains configuration settings
    title: str
        title for the plot
    comparisonSavePath: str or pathlib.Path, optional
        directory where the plots are saved; if None, the savePath of the first pathDict is used
    """
    cfgGen = cfg["GENERAL"]
    varNames = [var.strip() for var in cfgGen.get("statisticVariable").split("|") if var.strip() != ""]
    yLimMins = _splitYlim(cfgGen["boxplotYlimMin"], len(varNames), "boxplotYlimMin")
    yLimMaxs = _splitYlim(cfgGen["boxplotYlimMax"], len(varNames), "boxplotYlimMax")
    for varName, yLimMin, yLimMax in zip(varNames, yLimMins, yLimMaxs):
        plotBoxplotVariable(
            pathDictList,
            cfg,
            varName,
            yLimMin=yLimMin,
            yLimMax=yLimMax,
            title=title,
            comparisonSavePath=comparisonSavePath,
        )


def _splitYlim(yLimString, nVariables, cfgName):
    """split a y limit configuration (one value for all variables or one value per variable separated
    by |, empty entries: default limit) into a list with one entry (str) per variable"""
    yLims = [yLim.strip() for yLim in yLimString.split("|")]
    if len(yLims) == 1:
        return yLims * nVariables
    if len(yLims) != nVariables:
        message = (
            f"{cfgName} has {len(yLims)} values, but statisticVariable has {nVariables} variables. "
            "Give one value for all variables or one value per variable (separated by |)."
        )
        log.error(message)
        raise ValueError(message)
    return yLims


def plotBoxplotVariable(
    pathDictList, cfg, varName, yLimMin="", yLimMax="", title="", comparisonSavePath=None
):
    """
    shows and potentially saves Violinplot and Boxplot of one statistic variable for one or several study areas

    Parameters:
    -----------
    pathDictList: dict or list of dict
        one pathDict (single study area) or a list of pathDicts
        (one boxplot per study area, plotted side by side). Each pathDict should
        contain "pathToOutput", "savePath", "titleVariables" (with "simHash"),
        and optionally "studyAreaName" for the x-axis label.
    cfg: configparser Object
        contains configuration settings
    varName: str
        statistic variable that is plotted
    yLimMin, yLimMax: str
        y limits of the plot, empty: default limits
    title: str
        title for the plot
    comparisonSavePath: str or pathlib.Path, optional
        directory where the plot is saved; if None, the savePath of the first pathDict is used
    """
    # allow calling with a single pathDict like before
    if isinstance(pathDictList, dict):
        pathDictList = [pathDictList]

    cfgGen = cfg["GENERAL"]
    cfgSize = cfg["SIZECLASS"]
    centerOf = cfgGen.get("centerOfVariable")
    zDeltaType = cfgGen.get("zDeltaThalweg")
    ylabel = tools.getYlabelBoxplot(varName, zDeltaType)

    # --- collect data + labels for every study area ---
    dataList = []
    labels = []
    for pathDict in pathDictList:
        path = pathDict["pathToOutput"]
        dataNan = tools.getDataBoxplots(path, varName, centerOf, cfgGen.getfloat("rho"), zDeltaType)
        data = np.delete(dataNan, np.where(np.isnan(dataNan)))
        dataList.append(data)
        areaName = pathDict.get("studyAreaName", pathDict["titleVariables"]["simHash"])
        log.info(f"{areaName}: median {varName} = {np.nanmedian(data)}")
        labels.append(f"{areaName}\n(n = {len(data)})")

    nGroups = len(dataList)
    positions = np.arange(1, nGroups + 1)

    fig, ax2 = plt.subplots(figsize=(max(4, 1.4 * nGroups + 1.5), 5))
    fig.subplots_adjust(left=0.15, right=0.95, top=0.92, bottom=0.18)
    if cfgGen.getboolean("plotLogScale"):
        ax2.set_yscale("log")

    ax2.violinplot(dataList, positions=positions)
    ax2.boxplot(
        dataList,
        positions=positions,
        whis=0,
        widths=0.07,
        showfliers=False,
        medianprops={"color": "blue"},
        zorder=5,
    )
    ax2.set_xticks(positions, labels=labels, fontsize=13)
    ax2.set_xlim(0.25, nGroups + 0.75)

    # y limits: from the configuration (if set), otherwise defaults for some variables
    yLimDefaults = {"alphaIn": (19, 36), "velocity": (-1, 50)}
    yMin, yMax = yLimDefaults.get(varName, (None, None))
    if yLimMin != "":
        yMin = float(yLimMin)
    if yLimMax != "":
        yMax = float(yLimMax)
    ax2.set_ylim(bottom=yMin, top=yMax)

    # reference line ratio = 1 (effective = input)
    if varName in ["uMaxEffRatio", "alphaEffRatio"]:
        ax2.axhline(1, color="grey", linestyle="--", linewidth=1, zorder=2)

    # --- color background (size classes) - only depends on varName/ylim ---
    varLabel = None
    if "travelLength" in varName:
        varLabel = "travelLength"
        sizeName = "Runout\nsize"
    elif "impressure" in varName:
        varLabel = "impressure"
        sizeName = "Destructive\nsize"
    elif "relArea" in varName:
        varLabel = "relArea"
        sizeName = "Dimension\nsize"

    tools.logOverallStatistic(dataList, cfgSize, varLabel)

    if varLabel is not None:
        ysize1Max = cfgSize.getint(f"{varLabel}Size1Max")
        ysize2Max = cfgSize.getint(f"{varLabel}Size2Max")
        ysize3Max = cfgSize.getint(f"{varLabel}Size3Max")
        ysize4Max = cfgSize.getint(f"{varLabel}Size4Max")

        ysize1MaxCom = cfgSize.getint(f"{varLabel}Size1MaxCom")
        ysize2MaxCom = cfgSize.getint(f"{varLabel}Size2MaxCom")
        ysize3MaxCom = cfgSize.getint(f"{varLabel}Size3MaxCom")
        ysize4MaxCom = cfgSize.getint(f"{varLabel}Size4MaxCom")

        y_min, y_m = ax2.get_ylim()
        y_max = np.max([y_m, 1.1 * ysize4Max])
        ax2.axhspan(0, ysize1Max, facecolor="#" + cfgSize["colorSize1"], alpha=0.15, zorder=1)
        ax2.axhspan(ysize1Max, ysize2Max, facecolor="#" + cfgSize["colorSize2"], alpha=0.15, zorder=1)
        ax2.axhspan(ysize2Max, ysize3Max, facecolor="#" + cfgSize["colorSize3"], alpha=0.15, zorder=1)
        ax2.axhspan(ysize3Max, ysize4Max, facecolor="#" + cfgSize["colorSize4"], alpha=0.15, zorder=1)
        ax2.axhspan(ysize4Max, y_max, facecolor="#" + cfgSize["colorSize5"], alpha=0.15, zorder=1)

        class_lab = ""
        y_min, y_m = ax2.get_ylim()
        y_max = np.max([y_m, 1.1 * ysize4Max])
        textX = 0.4
        ax2.text(
            textX,
            0 + (ysize1Max * 0.75),
            f"{class_lab} 1",
            ha="center",
            va="center",
            color="#" + cfgSize["colorSize1"],
            fontsize=13,
        )
        ax2.text(
            textX,
            ysize1Max + (ysize2Max - ysize1Max) / 2,
            f"{class_lab} 2",
            ha="center",
            va="center",
            color="#" + cfgSize["colorSize2"],
            fontsize=13,
        )
        ax2.text(
            textX,
            ysize2Max + (ysize3Max - ysize2Max) / 2,
            f"{class_lab} 3",
            ha="center",
            va="center",
            color="#" + cfgSize["colorSize3"],
            fontsize=13,
        )
        ax2.text(
            textX,
            ysize3Max + (ysize4Max - ysize3Max) / 2,
            f"{class_lab} 4",
            ha="center",
            va="center",
            color="#" + cfgSize["colorSize4"],
            fontsize=13,
        )
        ax2.text(
            textX,
            ysize4Max + (y_max - ysize4Max) / 5,
            f"{class_lab} 5",
            ha="center",
            va="center",
            color="#" + cfgSize["colorSize5"],
            fontsize=13,
            zorder=5,
        )

        ax2.text(
            textX + 0.23,
            0.98,
            sizeName,
            transform=ax2.get_xaxis_transform(),
            ha="center",
            va="top",
            color="gray",
            bbox=dict(facecolor="#ededed", alpha=0.7, edgecolor="none"),
            fontsize=12,
            zorder=3,
        )
        ax2.set_yticks([ysize1Max, ysize2Max, ysize3Max, ysize4Max])
        ax2.set_yticklabels([ysize1MaxCom, ysize2MaxCom, ysize3MaxCom, ysize4MaxCom], fontsize=13)
        ax2.minorticks_off()

    plt.ylabel(ylabel, fontsize=13)
    if title == "" and len(pathDictList) == 1:
        title = f"thalwege {centerOf}"
    plt.title(title)
    plt.grid(True)

    # --- save: combine info from all study areas ---
    savePath = _getComparisonSavePath(pathDictList, comparisonSavePath)
    simhashCombined = "-".join(pd["titleVariables"]["simHash"] for pd in pathDictList)
    zdSuffix = (
        f"_{tools.getZDeltaFileSuffix(zDeltaType)}" if tools.isSimulatedZDeltaVariable(varName) else ""
    )
    filename = f"ThalwegStatistic_{simhashCombined}_{varName}_{centerOf}{zdSuffix}.png"
    fig.savefig(savePath / filename)
    plt.close(fig)
    log.info(f"Saved boxplot as {savePath / filename}")


def addPolygonToPlot(fileToPolygon, ax, color="#6900D1", linewidth=1.0, label=""):
    """
    add a polygon to a plot and its legend

    Parameters
    --------------
    fileToPolygon: pathlib Path
        path to file
    ax: plt.axis
        axis in which polygon is plotted
    color: str
        color of polygon
    linewidth: float
        linewidth of polygons
    label: str
        label for legend

    Returns
    ----------
    ax: plt.axis
        axis with added polygon
    """

    poygon = gpd.read_file(fileToPolygon)
    poygon.plot(ax=ax, edgecolor=color, linewidth=linewidth, facecolor="none", zorder=10)
    relPatch = Patch(edgecolor=color, facecolor="white", label=label)
    handles, labels = ax.get_legend_handles_labels()
    handles.append(relPatch)
    ax.legend(handles=handles)

    return ax


def addRelIdPolygonsToPlot(ax, pathDict, cfgGeneral, relId=None, label="Affected area"):
    """
    add the process path polygons (relIdPolygon output: *_pathPolygons.geojson, one polygon per release area)
    transparently to a plot and its legend; overlapping polygons appear darker

    Parameters
    -------------------
    ax: plt.axis
        axis in which the polygons are plotted
    pathDict: dict
        contains the simulation paths (pathToOutput)
    cfgGeneral: configparser SectionProxy
        GENERAL section with colorRelIdPolygon (hex without #), alphaRelIdPolygon (fill)
        and alphaRelIdPolygonEdge (outline)
    relId: int, optional
        if given, only the polygon of this release area (column PRA_id) is plotted
    label: str
        label of the polygons in the legend

    Returns
    ----------
    ax: plt.axis
        axis with added polygons
    """
    pathPolygons = tools.getPathPolygons(pathDict["pathToOutput"])
    if pathPolygons is None:
        log.warning("No relIdPolygon output (*_pathPolygons.geojson) found: no path polygons are plotted.")
        return ax
    if relId is not None and "PRA_id" in pathPolygons.columns:
        pathPolygons = pathPolygons[pathPolygons["PRA_id"].astype(int) == relId]
        if pathPolygons.empty:
            log.warning(f"No path polygon for release area {relId} found.")
            return ax

    rgb = to_rgb("#" + cfgGeneral.get("colorRelIdPolygon", "08306B"))
    faceColor = (*rgb, cfgGeneral.getfloat("alphaRelIdPolygon", fallback=0.1))
    edgeColor = (*rgb, cfgGeneral.getfloat("alphaRelIdPolygonEdge", fallback=0.4))
    pathPolygons.plot(ax=ax, facecolor=faceColor, edgecolor=edgeColor, linewidth=0.5, zorder=4.5)

    # legend entry as (empty) artist of the axis, so that it is kept when the legend is rebuilt later
    ax.fill([], [], facecolor=faceColor, edgecolor=edgeColor, linewidth=0.5, label=label)
    ax.legend()
    return ax


def addReleaseAreaToPlot(ax, pathDict, colorPra, linewidth=1):
    """
    if a release area in shp or geojson format is provided, add it to the plot

    Parameters
    -------------------
    ax: plt.axis
        axis in which release area is plotted
    pathDict: dict
        contains paths to avalacnhe directory
    colorPra: str
        color of PRAs
    linewidth: float
        line width of PRAs

    Returns
    ----------
    ax: plt.axis
        axis with added release area
    """

    filePath = tools.getReleaseAreaFile(pathDict["avalancheDir"] / "Inputs")
    if filePath != "":
        ax = addPolygonToPlot(filePath, ax, color=colorPra, linewidth=linewidth, label="Release area")
    else:
        log.info("No polygon file for a release area is found.")
    return ax


def _getComparisonSavePath(pathDictList, comparisonSavePath=None):
    """return the directory for plots that combine all study areas: comparisonSavePath if given
    (created if missing), otherwise the savePath of the first pathDict"""
    if comparisonSavePath is None:
        return pathDictList[0]["savePath"]
    comparisonSavePath = pathlib.Path(comparisonSavePath)
    comparisonSavePath.mkdir(parents=True, exist_ok=True)
    return comparisonSavePath


def plotEffectiveVsInputScatter(pathDictList, cfg, title="", comparisonSavePath=None):
    """
    scatter plot with a linear regression line for
    - effective runout angle vs. input alpha angle
    - effective runout angle starting at the release area top vs. input alpha angle
    - effective runout angle of the averaged (not extended) thalweg vs. input alpha angle
    - averaged travel angle (gamma) at the runout end vs. input alpha angle
    - effective runout angle of the averaged thalweg vs. averaged travel angle (gamma) at the runout end
    - effective max. velocity vs. input max. velocity
    One plot is created per study area (scatter + regression line); the travel angle
    and the velocity pair are shown as two panels of one figure (ThalwegRegression_TravelAngleVelocity_*). Plus one
    combined plot per variable pair showing only the regression lines of all
    study areas together for comparison (no scatter points there). The regression lines of the
    travel angle and the velocity pair are additionally shown together in one panel with twin axes
    (ThalwegRegression_TravelAngleVelocityOverlay_*_comparison, see plotTravelAngleVelocityOverlay).
    A y = x reference line is added to every plot, and x- and y-axis share
    the same limits so the y = x line is shown as a true diagonal.

    For the velocity pair, size-class background shading is added, using the
    same colors as plotBoxplot: horizontal bands for the effective max.
    velocity (converted from the impressure size-class pressure limits), and
    vertical bands for the input max. velocity (computed from SIZECLASS uMaxSize2 and deltaUMax
    as in mod2Mobility.sizeParameters.sizeToUmax, size class i ranges from size i to i + 1).
    Both are clipped to the region below the y = x diagonal,
    since they are shown starting from the left/bottom axis up to the
    diagonal. Since the input velocity boundaries no longer depend on the
    DEM, both shadings are identical for every study area and are therefore
    also shown in the combined plot.

    Parameters
    ------------
    pathDictList: list of dict
        one pathDict per study area (as produced by regionalThalwegAnalysisMain),
        must contain "pathToOutput", "savePath", "titleVariables" and
        optionally "studyAreaName"
    cfg: configparser Object
        contains configuration settings
    title: str
        title prefix for the plots
    comparisonSavePath: str or pathlib.Path, optional
        directory where the comparison plots (all study areas combined) are saved;
        if None, the savePath of the first pathDict is used. Per study area plots are
        always saved in the savePath of the respective pathDict
    """
    if isinstance(pathDictList, dict):
        pathDictList = [pathDictList]

    cfgGen = cfg["GENERAL"]
    cfgSize = cfg["SIZECLASS"]
    centerOf = cfgGen.get("centerOfVariable")
    rho = cfgGen.getfloat("rho")
    zDeltaType = cfgGen.get("zDeltaThalweg")
    zdSuffix = f"_{tools.getZDeltaFileSuffix(zDeltaType)}"

    # TODO: choose which alpha effective are useful!!!

    varPairs = [
        ("alphaIn", "alphaEff", "Input alpha angle (°)", "Effective runout angle (°)", "RunoutAngle"),
        (
            "alphaIn",
            "alphaEffRelTop",
            "Input alpha angle (°)",
            "Effective runout angle from release area top (°)",
            "RunoutAngleReleaseTop",
        ),
        (
            "alphaIn",
            "alphaEffAveraged",
            "Input alpha angle (°)",
            "Effective runout angle of averaged thalweg (°)",
            "RunoutAngleAveraged",
        ),
        (
            "alphaIn",
            "gammaEnd",
            "Input alpha angle (°)",
            "Averaged travel angle at runout end (°)",
            "TravelAngle",
        ),
        (
            "velocityIn",
            "velocityEff",
            "Input max. velocity (m/s)",
            f"Effective max. velocity (m/s)\n(zDelta {tools.getZDeltaLabel(zDeltaType)})",
            "Velocity",
        ),
    ]

    # collect data once per study area (reused for individual + combined plots)
    allData = []
    allNames = []
    for pathDict in pathDictList:
        data = tools.getEffectiveValues(pathDict["pathToOutput"], centerOf, zDeltaType=zDeltaType, rho=rho)
        allData.append(data)
        allNames.append(pathDict.get("studyAreaName", pathDict["titleVariables"]["simHash"]))

    savePath = _getComparisonSavePath(pathDictList, comparisonSavePath)
    simhashCombined = "-".join(pd["titleVariables"]["simHash"] for pd in pathDictList)

    sizeColors = [f"#{cfgSize[f'colorSize{i}']}" for i in range(1, 6)]

    # --- horizontal (effective velocity) class boundaries from impressure size classes ---
    yVelBoundaries = [
        helper.pressure2velocity(cfgSize.getint(f"impressureSize{i}Max"), rho) for i in range(1, 5)
    ]

    # --- vertical (input velocity) class boundaries ---
    # same function as the uMaxLim input values (mod2Mobility.sizeParameters.sizeToUmax):
    # uMax(size) = uMaxSize2 + (size - 2) * deltaUMax, size class i ranges from size i to i + 1,
    # i.e. its upper boundary is uMax(i + 1)
    uMaxSize2 = cfgSize.getfloat("uMaxSize2")
    deltaUMax = cfgSize.getfloat("deltaUMax")
    xVelBoundaries = [uMaxSize2 + (i + 1 - 2) * deltaUMax for i in range(1, 5)]

    # per study area, these pairs are plotted side by side in one figure instead of separate figures
    panelTags = ["TravelAngle", "Velocity"]
    panelData = [{} for _ in pathDictList]
    comparisonPanelArgs = {}

    for xKey, yKey, xlabel, ylabel, fileTag in varPairs:

        isVelocityPair = fileTag == "Velocity"

        # --- determine shared axis limits across ALL study areas for this variable pair ---
        xAllValid = (
            np.concatenate([data[xKey][~np.isnan(data[xKey]) & ~np.isnan(data[yKey])] for data in allData])
            if allData
            else np.array([])
        )
        yAllValid = (
            np.concatenate([data[yKey][~np.isnan(data[xKey]) & ~np.isnan(data[yKey])] for data in allData])
            if allData
            else np.array([])
        )

        if xAllValid.size == 0:
            # e.g. gamma is only available if it is saved in the thalweg files
            log.info(f"No valid {xKey}/{yKey} data found, no {fileTag} regression plot is created.")
            continue

        if xAllValid.size > 0 and yAllValid.size > 0:
            sharedMin = np.nanmin([xAllValid.min(), yAllValid.min()])
            sharedMax = np.nanmax([xAllValid.max(), yAllValid.max()])
            margin = 0.05 * (sharedMax - sharedMin) if sharedMax > sharedMin else 1.0
            sharedMin -= margin
            sharedMax += margin
        else:
            sharedMin, sharedMax = 0.0, 1.0

        if isVelocityPair:
            allBoundaryVals = yVelBoundaries + xVelBoundaries
            sharedMax = max(sharedMax, max(allBoundaryVals) * 1.05)
            yEdges = [sharedMin] + yVelBoundaries + [sharedMax]
            xEdges = [sharedMin] + xVelBoundaries + [sharedMax]

        shadingEdges = (xEdges, yEdges, sizeColors) if isVelocityPair else None

        # --- one scatter + regression plot per study area ---
        for iArea, (pathDict, data, areaName) in enumerate(zip(pathDictList, allData, allNames)):
            x, y = data[xKey], data[yKey]
            mask = ~np.isnan(x) & ~np.isnan(y)
            x, y = x[mask], y[mask]
            panelArgs = (x, y, areaName, xlabel, ylabel, sharedMin, sharedMax, shadingEdges)

            # these pairs are plotted as panels of one figure (see below)
            if fileTag in panelTags:
                panelData[iArea][fileTag] = panelArgs
                continue

            fig, ax = plt.subplots()
            plotRegressionPanel(ax, *panelArgs)
            ax.set_title(f"{title} {areaName}".strip())

            simhashArea = pathDict["titleVariables"]["simHash"]
            sfx = zdSuffix if "Velocity" in fileTag else ""
            filename = f"ThalwegRegression_{fileTag}_{simhashArea}_{centerOf}{sfx}.png"
            fig.savefig(pathDict["savePath"] / filename)
            plt.close(fig)
            log.info(f"Saved {fileTag} regression plot as {pathDict['savePath'] / filename}")

        # --- combined plot: only the regression lines of all study areas, no scatter points ---
        # no zDelta info (second line of the velocity label) in the comparison plots
        comparisonYlabel = ylabel.split("\n")[0]
        comparisonArgs = (xKey, yKey, xlabel, comparisonYlabel, sharedMin, sharedMax, shadingEdges)
        if fileTag in panelTags:
            comparisonPanelArgs[fileTag] = comparisonArgs

        figComb, axComb = plt.subplots()
        plotComparisonPanel(axComb, allData, allNames, *comparisonArgs, fitLimits=not isVelocityPair)
        axComb.set_title(f"{title} comparison of study areas".strip())

        sfx = zdSuffix if "Velocity" in fileTag else ""
        filenameComb = f"ThalwegRegression_{fileTag}_{simhashCombined}_{centerOf}{sfx}_comparison.png"
        figComb.savefig(savePath / filenameComb)
        plt.close(figComb)
        log.info(f"Saved combined {fileTag} regression plot as {savePath / filenameComb}")

    # --- combined comparison figure with the panel pairs side by side ---
    # (travel angle left, velocity right); the angle panel is zoomed to the extent of the regression lines
    compTags = [tag for tag in panelTags if tag in comparisonPanelArgs]
    if len(compTags) > 0:
        fig, axes = plt.subplots(1, len(compTags), figsize=(6 * len(compTags), 6), squeeze=False)
        for ax, tag in zip(axes[0], compTags):
            fitLimits = tag != "Velocity"
            plotComparisonPanel(ax, allData, allNames, *comparisonPanelArgs[tag], fitLimits=fitLimits)
        fig.suptitle(f"{title} comparison of study areas".strip())
        fig.tight_layout()

        fileTag = "".join(compTags)
        sfx = zdSuffix if "Velocity" in fileTag else ""
        filename = f"ThalwegRegression_{fileTag}_{simhashCombined}_{centerOf}{sfx}_comparison.png"
        fig.savefig(savePath / filename)
        plt.close(fig)
        log.info(f"Saved combined {fileTag} regression plot as {savePath / filename}")

    # --- combined comparison figure with both panel pairs in ONE panel (twin axes, no shading) ---
    if all(tag in comparisonPanelArgs for tag in panelTags):
        fig = plotTravelAngleVelocityOverlay(
            allData, allNames, comparisonPanelArgs["TravelAngle"][:4], comparisonPanelArgs["Velocity"][:4]
        )
        fig.suptitle(f"{title} comparison of study areas".strip())
        fig.tight_layout()

        filename = f"ThalwegRegression_TravelAngleVelocityOverlay_{simhashCombined}_{centerOf}{zdSuffix}_comparison.png"
        fig.savefig(savePath / filename)
        plt.close(fig)
        log.info(f"Saved combined TravelAngleVelocityOverlay regression plot as {savePath / filename}")

    # --- one figure per study area with the panel pairs side by side ---
    for pathDict, areaName, panels in zip(pathDictList, allNames, panelData):
        tags = [tag for tag in panelTags if tag in panels]
        if len(tags) == 0:
            continue

        fig, axes = plt.subplots(1, len(tags), figsize=(6 * len(tags), 6), squeeze=False)
        for ax, tag in zip(axes[0], tags):
            plotRegressionPanel(ax, *panels[tag])
        fig.suptitle(f"{title} {areaName}".strip())
        fig.tight_layout()

        simhashArea = pathDict["titleVariables"]["simHash"]
        fileTag = "".join(tags)
        sfx = zdSuffix if "Velocity" in fileTag else ""
        filename = f"ThalwegRegression_{fileTag}_{simhashArea}_{centerOf}{sfx}.png"
        fig.savefig(pathDict["savePath"] / filename)
        plt.close(fig)
        log.info(f"Saved {fileTag} regression plot as {pathDict['savePath'] / filename}")


def plotComparisonPanel(
    ax,
    allData,
    allNames,
    xKey,
    yKey,
    xlabel,
    ylabel,
    sharedMin,
    sharedMax,
    shadingEdges=None,
    fitLimits=False,
):
    """
    plot only the regression lines of all study areas (no scatter points) with a y = x reference line

    Parameters
    -----------
    ax: matplotlib axis
    allData: list of dict
        effective values per study area (as returned by tools.getEffectiveValues)
    allNames: list of str
        name of each study area (used in the legend)
    xKey, yKey: str
        keys of the variables in allData to plot on the x- and y-axis
    xlabel, ylabel: str
        axis labels
    sharedMin, sharedMax: float
        shared axis limits (identical for x and y)
    shadingEdges: tuple or None
        (xEdges, yEdges, colors) for the size class shading (see _addSizeClassShading), None for no shading
    fitLimits: bool
        if True, the (shared) axis limits are set to the extent of the regression lines (plus a small
        margin) instead of sharedMin/sharedMax, so the regression lines fill the axis
    """
    fitLines = _getRegressionLines(allData, allNames, xKey, yKey)

    if fitLimits and len(fitLines) > 0:
        sharedMin, sharedMax = _getRegressionLineExtent(fitLines)

    if shadingEdges is not None:
        xEdges, yEdges, colors = shadingEdges
        _addSizeClassShading(ax, yEdges, colors, sharedMin, sharedMax, axis="y")
        _addSizeClassShading(ax, xEdges, colors, sharedMin, sharedMax, axis="x")

    for _, n, xFit, yFit, label in fitLines:
        ax.plot(xFit, yFit, zorder=4, label=f"{label} (n = {n})")

    ax.plot([sharedMin, sharedMax], [sharedMin, sharedMax], "k:", linewidth=1, zorder=4, label="y = x")

    ax.set_xlim(sharedMin, sharedMax)
    ax.set_ylim(sharedMin, sharedMax)
    ax.set_aspect("equal", adjustable="box")

    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.legend()
    ax.grid(True, zorder=0)


def plotTravelAngleVelocityOverlay(allData, allNames, alphaArgs, velocityArgs):
    """
    plot the regression lines of the travel angle pair (gammaEnd vs. alphaIn) and the velocity pair
    (velocityEff vs. velocityIn) of all study areas in one panel (no scatter points, no size class shading)

    The angle pair uses the top (input) and left (effective) axis, the velocity pair the bottom (input)
    and right (effective) axis. Both pairs have identical x- and y-limits and the panel is square, so the
    diagonal is the y = x line of both pairs. The limits are chosen such that both pairs have the same
    number of tick intervals, so the grid lines of both pairs coincide.
    Each study area has one color, the travel angle lines are solid, the velocity lines dashed.

    Parameters
    -----------
    allData: list of dict
        effective values per study area (as returned by tools.getEffectiveValues)
    allNames: list of str
        name of each study area (used in the legend)
    alphaArgs, velocityArgs: tuple
        (xKey, yKey, xlabel, ylabel) of the travel angle and the velocity pair

    Returns
    -----------
    fig: matplotlib figure
    """
    xKeyA, yKeyA, xlabelA, ylabelA = alphaArgs
    xKeyV, yKeyV, xlabelV, ylabelV = velocityArgs
    linesAlpha = _getRegressionLines(allData, allNames, xKeyA, yKeyA)
    linesVel = _getRegressionLines(allData, allNames, xKeyV, yKeyV)

    (loA, stepA), (loV, stepV), nIntervals = _alignedAxisLimits(
        _getRegressionLineExtent(linesAlpha, marginFactor=0.02),
        _getRegressionLineExtent(linesVel, marginFactor=0.02),
    )
    hiA, hiV = loA + nIntervals * stepA, loV + nIntervals * stepV

    fig, axVel = plt.subplots(figsize=(8, 8))
    axVel.set_box_aspect(1)
    # second axis on top of the velocity axis, sharing its position (alpha: top and left axis)
    axAlpha = axVel.inset_axes([0, 0, 1, 1])
    axAlpha.patch.set_visible(False)

    for iArea, _, xFit, yFit, _ in linesVel:
        axVel.plot(xFit, yFit, color=f"C{iArea}", linestyle="--", zorder=4)
    for iArea, _, xFit, yFit, _ in linesAlpha:
        axAlpha.plot(xFit, yFit, color=f"C{iArea}", linestyle="-", zorder=4)
    axVel.plot([loV, hiV], [loV, hiV], "k:", linewidth=1, zorder=4)

    for ax, lo, hi, step in [(axVel, loV, hiV, stepV), (axAlpha, loA, hiA, stepA)]:
        ax.set_xlim(lo, hi)
        ax.set_ylim(lo, hi)
        ax.xaxis.set_major_locator(MultipleLocator(step))
        ax.yaxis.set_major_locator(MultipleLocator(step))

    axVel.xaxis.tick_bottom()
    axVel.yaxis.tick_right()
    axVel.yaxis.set_label_position("right")
    axVel.set_xlabel(xlabelV)
    axVel.set_ylabel(ylabelV)
    axAlpha.xaxis.tick_top()
    axAlpha.xaxis.set_label_position("top")
    axAlpha.yaxis.tick_left()
    axAlpha.set_xlabel(xlabelA)
    axAlpha.set_ylabel(ylabelA)
    # grid lines of both pairs coincide, so only the velocity grid is drawn
    axVel.grid(True, zorder=0)

    # legend: one entry per study area (color), plus the line style of each pair
    nAlpha = {iArea: n for iArea, n, _, _, _ in linesAlpha}
    nVel = {iArea: n for iArea, n, _, _, _ in linesVel}
    handles = []
    for iArea, areaName in enumerate(allNames):
        if iArea not in nAlpha and iArea not in nVel:
            continue
        nLabel = rf"n$_\alpha$ = {nAlpha.get(iArea, 0)}, n$_u$ = {nVel.get(iArea, 0)}"
        handles.append(Patch(color=f"C{iArea}", label=f"{areaName} ({nLabel})"))
    handles += [
        Line2D([], [], color="k", linestyle="-", label="travel angle vs. alpha (top / left axis)"),
        Line2D([], [], color="k", linestyle="--", label="max. velocity (bottom / right axis)"),
        Line2D([], [], color="k", linestyle=":", linewidth=1, label="y = x"),
    ]
    axAlpha.legend(handles=handles, loc="upper left")

    return fig


def _getRegressionLines(allData, allNames, xKey, yKey):
    """
    linear regression line of yKey vs. xKey per study area (over the data range of xKey)

    Returns
    -----------
    fitLines: list of tuple
        (index of study area, number of values, xFit, yFit, name of study area) per study area
        with at least two valid values
    """
    fitLines = []
    for iArea, (data, areaName) in enumerate(zip(allData, allNames)):
        x, y = data[xKey], data[yKey]
        mask = ~np.isnan(x) & ~np.isnan(y)
        x, y = x[mask], y[mask]

        if len(x) < 2:
            log.info(f"Not enough data for {areaName} ({xKey} vs {yKey}) to fit a regression line.")
            continue

        coeffs = np.polyfit(x, y, 1)
        xFit = np.linspace(np.nanmin(x), np.nanmax(x), 100)
        yFit = np.polyval(coeffs, xFit)
        fitLines.append((iArea, len(x), xFit, yFit, areaName))
    return fitLines


def _getRegressionLineExtent(fitLines, marginFactor=0.05):
    """common min. and max. of the x- and y-values of all regression lines, plus a margin of
    marginFactor * range (1 if the range is 0); (0, 1) if there is no regression line"""
    if len(fitLines) == 0:
        return 0.0, 1.0
    allFit = np.concatenate([np.concatenate([xFit, yFit]) for _, _, xFit, yFit, _ in fitLines])
    fitMin, fitMax = np.nanmin(allFit), np.nanmax(allFit)
    margin = marginFactor * (fitMax - fitMin) if fitMax > fitMin else 1.0
    return fitMin - margin, fitMax + margin


def _alignedAxisLimits(limitsA, limitsB, nIntervalsRange=range(4, 9)):
    """
    lower axis limit and tick step for two variables shown on twin axes, so that both cover their
    limits with the same number of "nice" tick intervals (step 1, 2, 2.5 or 5 x 10^k) and their tick
    marks (and grid lines) coincide. The number of intervals with the least unused axis range is chosen.

    Parameters
    -----------
    limitsA, limitsB: tuple
        (min, max) that has to be covered by the axis of variable A and B
    nIntervalsRange: iterable of int
        number of tick intervals to test

    Returns
    -----------
    (loA, stepA), (loB, stepB), nIntervals: lower axis limit and tick step of A and B, number of intervals;
        upper axis limit = lo + nIntervals * step
    """

    def _niceAxis(limits, nIntervals):
        rawStep = (limits[1] - limits[0]) / nIntervals
        exponent = np.floor(np.log10(rawStep))
        candidates = sorted(m * 10**e for e in (exponent, exponent + 1) for m in (1, 2, 2.5, 5))
        for step in [s for s in candidates if s >= rawStep]:
            lo = np.floor(limits[0] / step) * step
            if lo + nIntervals * step >= limits[1]:
                return lo, step
        # not reached: step >= 5 * rawStep always covers the limits
        return limits[0], rawStep

    best = None
    for nIntervals in nIntervalsRange:
        loA, stepA = _niceAxis(limitsA, nIntervals)
        loB, stepB = _niceAxis(limitsB, nIntervals)
        # fraction of the axis range covered by the limits (product of both variables)
        coverageA = (limitsA[1] - limitsA[0]) / (nIntervals * stepA)
        coverageB = (limitsB[1] - limitsB[0]) / (nIntervals * stepB)
        coverage = coverageA * coverageB
        if best is None or coverage > best[0]:
            best = (coverage, (loA, stepA), (loB, stepB), nIntervals)
    return best[1:]


def plotRegressionPanel(ax, x, y, areaName, xlabel, ylabel, sharedMin, sharedMax, shadingEdges=None):
    """
    scatter plot of one study area with a linear regression line and a y = x reference line

    Parameters
    -----------
    ax: matplotlib axis
    x, y: numpy array
        data without nans
    areaName: str
        name of study area (used in the legend)
    xlabel, ylabel: str
        axis labels
    sharedMin, sharedMax: float
        shared axis limits (identical for x and y)
    shadingEdges: tuple or None
        (xEdges, yEdges, colors) for the size class shading (see _addSizeClassShading), None for no shading
    """
    if shadingEdges is not None:
        xEdges, yEdges, colors = shadingEdges
        _addSizeClassShading(ax, yEdges, colors, sharedMin, sharedMax, axis="y")
        _addSizeClassShading(ax, xEdges, colors, sharedMin, sharedMax, axis="x")

    ax.scatter(x, y, s=8, alpha=0.6, color="k", zorder=3, label=f"{areaName} (n = {len(x)})")

    if len(x) > 1:
        coeffs = np.polyfit(x, y, 1)
        xFit = np.linspace(np.nanmin(x), np.nanmax(x), 100)
        ax.plot(
            xFit,
            np.polyval(coeffs, xFit),
            "r--",
            zorder=4,
            label=f"fit: y = {coeffs[0]:.2f}x + {coeffs[1]:.2f}",
        )

    ax.plot([sharedMin, sharedMax], [sharedMin, sharedMax], "k:", linewidth=1, zorder=4, label="y = x")

    ax.set_xlim(sharedMin, sharedMax)
    ax.set_ylim(sharedMin, sharedMax)
    ax.set_aspect("equal", adjustable="box")

    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.legend()
    ax.grid(True, zorder=0)


def _addSizeClassShading(ax, edges, colors, sharedMin, sharedMax, axis):
    """
    add background shading for size classes, clipped to the region below
    the y = x diagonal (same coloring style as the size class shading in
    plotBoxplot, but as a triangular area instead of a full axhspan/axvspan)

    Parameters
    -----------
    ax: matplotlib axis
    edges: list of float
        class boundaries including the outer axis limits, e.g.
        [sharedMin, b1, b2, b3, b4, sharedMax] -> 5 classes
    colors: list of str
        one color per class (len(edges) - 1 colors)
    sharedMin, sharedMax: float
        shared axis limits (identical for x and y, since aspect is "equal")
    axis: str
        "y" for horizontal bands (classes defined along the y-axis, shading
        fills from the left up to the diagonal), "x" for vertical bands
        (classes defined along the x-axis, shading fills from the bottom
        up to the diagonal)
    """
    if axis == "y":
        for i in range(len(edges) - 1):
            # only shade the region left of y = x (between x = sharedMin and x = y)
            yLow = np.clip(edges[i], sharedMin, sharedMax)
            yHigh = np.clip(edges[i + 1], sharedMin, sharedMax)
            if yHigh <= yLow:
                continue
            ax.fill(
                [sharedMin, yLow, yHigh, sharedMin],
                [yLow, yLow, yHigh, yHigh],
                color=colors[i],
                alpha=0.15,
                linewidth=0,
                zorder=1,
            )
    else:
        for i in range(len(edges) - 1):
            # only shade the region below y = x (between y = sharedMin and y = x)
            xLow = np.clip(edges[i], sharedMin, sharedMax)
            xHigh = np.clip(edges[i + 1], sharedMin, sharedMax)
            if xHigh <= xLow:
                continue
            ax.fill(
                [xLow, xHigh, xHigh, xLow],
                [sharedMin, sharedMin, xHigh, xLow],
                color=colors[i],
                alpha=0.15,
                linewidth=0,
                zorder=1,
            )
