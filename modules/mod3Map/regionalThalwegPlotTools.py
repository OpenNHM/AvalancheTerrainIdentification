"""
Plotting functions for regional thalweg plots
"""

import numpy as np
import logging
from cmcrameri import cm as cmapCrameri
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap, LinearSegmentedColormap, Normalize, to_rgb
from matplotlib.cm import ScalarMappable
from matplotlib.ticker import MaxNLocator
import matplotlib.patheffects as pe
from matplotlib.patches import Patch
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
        "zdelta": "max. zDelta [m]",
        "fpTravelAngle": "Max. travel angle [°]",
        "travelLength": "Max. travel length [m]",
        "velocityMax": "Max. velocity [m/s]",
        "relIdCount": "Number of overlapping paths",
        "": "",
    }
    if variable == "relIdCount":
        # number of release areas reaching each cell; if not available: plot the affected area
        try:
            tools.getRasterFile(pathDict["pathToOutput"], variable="relIdCount")
        except FileNotFoundError:
            log.warning("No relIdCount raster found: the affected area is plotted instead.")
            variable = "affectedArea"
    if variable == "velocityMax":
        variableOut = "zdelta"
    else:
        variableOut = variable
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

    ax.set_xlabel("x [m]")
    ax.set_ylabel("y [m]")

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
    dataThalweg: dict
        profile of thalweg that is highlighted here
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
        ax.plot(dataThalweg["x"], dataThalweg["y"], "-", c=colorThalweg, zorder=6)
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
        zDeltaMax (float or int): input parameter of the simulation: zDelta Maximum threshold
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

    # get FlowPy input parameter
    if "alpha" in dataThalweg.keys():
        alpha = dataThalweg["alpha"]
        exp = dataThalweg["exponent"]
        zDeltaMax = dataThalweg["zDeltaMax"]
    else:
        alpha = None
        exp = None
        zDeltaMax = None

    s_max = s[zdelta == np.nanmax(zdelta)]
    z_max = z[zdelta == np.nanmax(zdelta)]
    zdelta_max = zdelta[zdelta == np.nanmax(zdelta)]

    # calculate effective runout angle
    angle_rad = np.arctan((np.nanmax(z) - np.nanmin(z)) / (np.nanmax(s) - np.nanmin(s)))
    angle_degrees = np.rad2deg(angle_rad)

    ds = np.nanmax(s) - np.nanmin(s)
    dh = ds * np.tan(np.deg2rad(alpha))

    ax.hlines(
        np.nanmax(z) - dh, ds * 0.85, s[indInPath[0]] + ds, colors="k", linestyles="dotted", linewidths=0.7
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
    (p1,) = ax.plot(np.nan, np.nan, linestyle="none", label="Model input\nparameter")
    (p2,) = ax.plot(
        [s[indInPath[0]], ds + s[indInPath[0]]],
        [np.nanmax(z), np.nanmax(z) - dh],
        "k--",
        linewidth=0.7,
        label=rf"""$\alpha_{{input}}$ = {np.round(alpha, 1)}°""" if alpha is not None else "",
    )
    # dummy for legend group
    (p3,) = ax.plot(np.nan, np.nan, linestyle="none", label="Model results &\nderived metrics")
    (p4,) = ax.plot(s, [d + z for d, z in zip(z, zdelta)], "r", lw=2, label="$z^{vel}$")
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
        label="$v_{max}$ = " + str(np.round(np.sqrt(zdelta_max[0] * 2 * 9.81), 1)) + " m/s",
    )
    (p6,) = ax.plot(
        [s[indInPath[0]], s[indInPath[-1]]],
        [z[indInPath[0]], z[indInPath[-1]]],
        color="k",
        linestyle="--",
        linewidth=1.1,
        label=rf"""$\alpha_{{eff}}$ = {np.round(angle_degrees, 1)}°""",zorder=20
    )

    (p7,) = ax.plot(
        [s[indInPath[0]], s[indInPath[-1]]],
        [np.nanmin(z)] * 2,
        color="grey",
        linewidth=1,
        linestyle="--",
        label=rf"""$\Delta$s = {np.round(s[indInPath[-1]] - s[indInPath[0]], 1)} m""",
    )
    p8 = ax.vlines(
        x=s[indInPath[0]],
        ymin=z[indInPath[-1]],
        ymax=z[indInPath[0]],
        color="silver",
        linestyle="--",
        linewidth=1,
        label=(rf"$\Delta z = {np.round(z[indInPath[0]] - z[indInPath[-1]], 1)}$ m"),
    )

    # ax.text(s_max[0] + 1, z_max[0] + zdelta_max[0]/2, '$v_{max}$ = ' + str(np.round(np.sqrt(zdelta_max[0] * 2 * 9.81),1)) + ' m/s', va = 'center')
    # ax.text((max(s)/5*4), min(z) + (max(z) - min(z)) / 22, fr'{angle_degrees:.1f}°', fontsize=11, ha='center')
    # ax.text((ds*0.88), (max(z)-dh) * 1.05, fr'{alpha:.1f}°', fontsize=11, ha='center')
    ax.set(xlabel="Horizontal distance [m]")
    ax.set(ylabel="Elevation [m]")
    ax.legend(handles=[p1, p2, p3, p4, p5, p6, p7, p8], loc="upper right")  # , bbox_to_anchor=(1, 1))

    '''
    ax.text(
        max(s) * 0.5,
        max(z) * 0.95,
        (
            f"""model parameters: \n alpha: {alpha}° \n exp: {np.round(exp, 1)} \n $Z^{{vel}}_{{max}}$: {np.round(zDeltaMax, 1)} m \n $v_{{max}}$: {round(np.sqrt(zDeltaMax * 2 * 9.81), 1)} m/s"""
            if alpha is not None
            else ""
        ),
        va="top",
        ha="left",
    )'''

    return ax


def plotBoxplot(pathDictList, cfg, title=""):
    """
    shows and potentially saves Violinplot and Boxplot for one or several study areas

    Parameters:
    -----------
    pathDictList: dict or list of dict
        one pathDict (single study area) or a list of pathDicts
        (one boxplot per study area, plotted side by side). Each pathDict should
        contain "pathToOutput", "savePath", "titleVariables" (with "simHash"),
        and optionally "studyAreaName" for the x-axis label.
    cfg: configparser Object
        contains configuration settings
    title: str
        title for the plot
    """
    # allow calling with a single pathDict like before
    if isinstance(pathDictList, dict):
        pathDictList = [pathDictList]

    cfgGen = cfg["GENERAL"]
    cfgSize = cfg["SIZECLASS"]
    varName = cfgGen.get("statisticVariable")
    centerOf = cfgGen.get("centerOfVariable")
    ylabel = tools.getYlabelBoxplot(varName)

    # --- collect data + labels for every study area ---
    dataList = []
    labels = []
    for pathDict in pathDictList:
        path = pathDict["pathToOutput"]
        dataNan = tools.getDataBoxplots(path, varName, centerOf, cfgGen.getfloat("rho"))
        data = np.delete(dataNan, np.where(np.isnan(dataNan)))
        dataList.append(data)
        areaName = pathDict.get("studyAreaName", pathDict["titleVariables"]["simHash"])
        print(areaName, " : ", np.nanmedian(data))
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

    if cfgGen["boxplotYlimMin"] == "":
        cfgGen["boxplotYlimMin"] = "0"
    if cfgGen["boxplotYlimMax"] != "":
        ax2.set_ylim([cfgGen.getfloat("boxplotYlimMin"), cfgGen.getfloat("boxplotYlimMax")])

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

    if varName == "alphaIn":
        ax2.set_ylim([19, 36])
    if varName in ["velocityIn", "velocity"]:
        ax2.set_ylim([-1, 50])

    plt.ylabel(ylabel, fontsize=13)
    if title == "" and len(pathDictList) == 1:
        title = f"thalwege {centerOf}"
    plt.title(title)
    plt.grid(True)

    # --- save: combine info from all study areas ---
    savePath = pathDictList[0]["savePath"]
    simhashCombined = "-".join(pd["titleVariables"]["simHash"] for pd in pathDictList)
    filename = f"ThalwegStatistic_{simhashCombined}_{varName}_{centerOf}.png"
    fig.savefig(savePath / filename)
    log.info(f"Saved boxplot path as {savePath / filename}")


def plotScatterInputEffective(pathDict, cfg, title=""):
    """
    shows and potentially saves Violinplot and Boxplot

    Parameters:
    -----------
    path: str
        OutputPath of the FlowPy simulation
    dataNan: np.array
        data that is analysed and plotted (can contain nans)
    title: str
        title for the plot
    """
    path = pathDict["pathToOutput"]
    cfgGen = cfg["GENERAL"]
    cfgSize = cfg["SIZECLASS"]
    varName = cfgGen.get("statisticVariable")
    centerOf = cfgGen.get("centerOfVariable")

    if varName in ["velocity", "velocityMaxIn", "velocityAveraged"]:
        # dataNanIn = getDataBoxplots(path, "velocityIn", centerOf)
        # dataNanEff = getDataBoxplots(path, "velocity", centerOf)
        # TODO: think of a better way!
        dataDict = tools.maxParameterOfAllThalwegs(path, ["test"], centerOf)
        dataNanIn = dataDict["velocityIn"]
        # dataNanEff = zDelta2velocity(np.array(dataDict["zdelta"]))
        dataNanEff = dataDict["velocity"]

    else:
        return

    fig, ax2 = plt.subplots()  # figsize = [4,5])
    # fig.tight_layout()
    labels = [f" (n = {len(dataNanEff)})"]

    ax2.scatter(dataNanIn, dataNanEff, s=0.4)
    maxlim = np.nanmax([dataNanIn, dataNanEff])

    ax2.plot([0, maxlim + 5], [0, maxlim + 5], c="k", linestyle="--")

    # Color background
    if varName in ["travelLengthMax", "impressure"]:
        ysize1Max = cfgSize.getint(f"{varName}Size1Max")
        ysize2Max = cfgSize.getint(f"{varName}Size2Max")
        ysize3Max = cfgSize.getint(f"{varName}Size3Max")
        ysize4Max = cfgSize.getint(f"{varName}Size4Max")
        y_min, y_max = ax2.get_ylim()
        y_max = np.max([y_max, 1.1 * ysize4Max])
        ax2.axhspan(0, ysize1Max, facecolor="#" + cfgSize["colorSize1"], alpha=0.2)  # Avalanche size 1
        ax2.axhspan(
            ysize1Max,
            ysize2Max,
            facecolor="#" + cfgSize["colorSize2"],
            alpha=0.2,
        )  # size 2
        ax2.axhspan(
            ysize2Max,
            ysize3Max,
            facecolor="#" + cfgSize["colorSize3"],
            alpha=0.2,
        )  # size 3
        ax2.axhspan(
            ysize3Max,
            ysize4Max,
            facecolor="#" + cfgSize["colorSize4"],
            alpha=0.2,
        )  # size 4
        ax2.axhspan(ysize4Max, y_max, facecolor="#" + cfgSize["colorSize5"], alpha=0.2)  # size 5

        # if varName == "impressure":
        #    class_lab = "$C_{ip}$"
        # elif varName == "path_area":
        #   class_lab = "$B_{aa}$"
        # elif varName == "travelLengthMax":
        #    class_lab = "$E_{rl}$"
        # else:
        #    class_lab = ""
        class_lab = ""

        ax2.text(
            1.5,
            0 + (ysize1Max * 0.75),
            f"{class_lab} 1",
            ha="center",
            va="center",
            color="#" + cfgSize["colorSize1"],
            fontsize=13,
        )
        ax2.text(
            1.5,
            ysize1Max + (ysize2Max - ysize1Max) / 2,
            f"{class_lab} 2",
            ha="center",
            va="center",
            color="#" + cfgSize["colorSize2"],
            fontsize=13,
        )
        ax2.text(
            1.5,
            ysize2Max + (ysize3Max - ysize2Max) / 2,
            f"{class_lab} 3",
            ha="center",
            va="center",
            color="#" + cfgSize["colorSize3"],
            fontsize=13,
        )
        ax2.text(
            1.5,
            ysize3Max + (ysize4Max - ysize3Max) / 2,
            f"{class_lab} 4",
            ha="center",
            va="center",
            color="#" + cfgSize["colorSize4"],
            fontsize=13,
        )
        ax2.text(
            1.5,
            ysize4Max + (y_max - ysize4Max) / 2,
            f"{class_lab} 5",
            ha="center",
            va="center",
            color="#" + cfgSize["colorSize5"],
            fontsize=13,
        )
        ax2.set_yticks([ysize1Max, ysize2Max, ysize3Max, ysize4Max])
        ax2.set_yticklabels([ysize1Max, ysize2Max, ysize3Max, ysize4Max], fontsize=13)

    if varName == "alphaIn":
        ax2.set_ylim([19, 36])
    if varName in ["velocityMaxIn", "velocity", "velocityAveraged"]:
        ax2.set_ylim([-1, 60])
        plt.ylabel("effective max. velocity [m/s]", fontsize=13)
        plt.xlabel("input (model parameter) max. velocity [m/s]", fontsize=13)

    if title == "":
        title = f"thalwege {centerOf}"
    plt.title(title)
    plt.grid(True)
    savePath = pathDict["savePath"]
    simhash = pathDict["titleVariables"]["simHash"]
    filename = f"ThalwegScatter_{simhash}_{varName}_{centerOf}.png"
    fig.savefig(savePath / filename)
    log.info(f"Saved boxplot path as {savePath / filename}")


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


def plotEffectiveVsInputScatter(pathDictList, cfg, title=""):
    """
    scatter plot with a linear regression line for
    - effective runout angle vs. input alpha angle
    - effective max. velocity vs. input max. velocity
    One plot is created per study area (scatter + regression line), plus one
    combined plot per variable pair showing only the regression lines of all
    study areas together for comparison (no scatter points there).
    A y = x reference line is added to every plot, and x- and y-axis share
    the same limits so the y = x line is shown as a true diagonal.

    For the velocity pair, size-class background shading is added, using the
    same colors as plotBoxplot: horizontal bands for the effective max.
    velocity (converted from the impressure size-class pressure limits), and
    vertical bands for the input max. velocity (currently fixed values,
    see TODO below). Both are clipped to the region below the y = x diagonal,
    since they are shown starting from the left/bottom axis up to the
    diagonal. Since the input velocity boundaries no longer depend on the
    DEM, both shadings are identical for every study area and are therefore
    also shown in the combined plot.

    Parameters
    ------------
    pathDictList: list of dict
        one pathDict per study area (as produced by regionalThalweg2DPlotMain),
        must contain "pathToOutput", "savePath", "titleVariables" and
        optionally "studyAreaName"
    cfg: configparser Object
        contains configuration settings
    title: str
        title prefix for the plots
    """
    if isinstance(pathDictList, dict):
        pathDictList = [pathDictList]

    cfgGen = cfg["GENERAL"]
    cfgSize = cfg["SIZECLASS"]
    centerOf = cfgGen.get("centerOfVariable")
    rho = cfgGen.getfloat("rho")

    varPairs = [
        ("alphaIn", "alphaEff", "Input alpha angle [°]", "Effective runout angle [°]", "RunoutAngle"),
        (
            "velocityIn",
            "velocityEff",
            "Input max. velocity [m/s]",
            "Effective max. velocity [m/s]",
            "Velocity",
        ),
    ]

    # collect data once per study area (reused for individual + combined plots)
    allData = []
    allNames = []
    for pathDict in pathDictList:
        data = tools.getEffectiveVsInputData(pathDict["pathToOutput"], centerOf)
        allData.append(data)
        allNames.append(pathDict.get("studyAreaName", pathDict["titleVariables"]["simHash"]))

    savePath = pathDictList[0]["savePath"]
    simhashCombined = "-".join(pd["titleVariables"]["simHash"] for pd in pathDictList)

    sizeColors = [f"#{cfgSize[f'colorSize{i}']}" for i in range(1, 6)]

    # --- horizontal (effective velocity) class boundaries from impressure size classes ---
    yVelBoundaries = [
        tools.pressure2velocity(cfgSize.getint(f"impressureSize{i}Max"), rho) for i in range(1, 5)
    ]

    # --- vertical (input velocity) class boundaries ---
    # TODO: substitute that with sizeparams function
    xVelBoundaries = [20, 35, 50, 65]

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

        # --- one scatter + regression plot per study area ---
        for pathDict, data, areaName in zip(pathDictList, allData, allNames):
            x, y = data[xKey], data[yKey]
            mask = ~np.isnan(x) & ~np.isnan(y)
            x, y = x[mask], y[mask]

            fig, ax = plt.subplots()

            if isVelocityPair:
                _addSizeClassShading(ax, yEdges, sizeColors, sharedMin, sharedMax, axis="y")
                _addSizeClassShading(ax, xEdges, sizeColors, sharedMin, sharedMax, axis="x")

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

            ax.plot(
                [sharedMin, sharedMax], [sharedMin, sharedMax], "k:", linewidth=1, zorder=4, label="y = x"
            )

            ax.set_xlim(sharedMin, sharedMax)
            ax.set_ylim(sharedMin, sharedMax)
            ax.set_aspect("equal", adjustable="box")

            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
            ax.set_title(f"{title} {areaName}".strip())
            ax.legend()
            ax.grid(True, zorder=0)

            simhashArea = pathDict["titleVariables"]["simHash"]
            filename = f"ThalwegRegression_{fileTag}_{simhashArea}_{centerOf}.png"
            fig.savefig(pathDict["savePath"] / filename)
            plt.close(fig)
            log.info(f"Saved {fileTag} regression plot as {pathDict['savePath'] / filename}")

        # --- combined plot: only the regression lines of all study areas, no scatter points ---
        figComb, axComb = plt.subplots()

        if isVelocityPair:
            _addSizeClassShading(axComb, yEdges, sizeColors, sharedMin, sharedMax, axis="y")
            _addSizeClassShading(axComb, xEdges, sizeColors, sharedMin, sharedMax, axis="x")

        for data, areaName in zip(allData, allNames):
            x, y = data[xKey], data[yKey]
            mask = ~np.isnan(x) & ~np.isnan(y)
            x, y = x[mask], y[mask]

            if len(x) < 2:
                log.info(f"Not enough data for {areaName} ({fileTag}) to fit a regression line.")
                continue

            coeffs = np.polyfit(x, y, 1)
            xFit = np.linspace(np.nanmin(x), np.nanmax(x), 100)
            axComb.plot(xFit, np.polyval(coeffs, xFit), zorder=4, label=f"{areaName} (n = {len(x)})")

        axComb.plot(
            [sharedMin, sharedMax], [sharedMin, sharedMax], "k:", linewidth=1, zorder=4, label="y = x"
        )

        axComb.set_xlim(sharedMin, sharedMax)
        axComb.set_ylim(sharedMin, sharedMax)
        axComb.set_aspect("equal", adjustable="box")

        axComb.set_xlabel(xlabel)
        axComb.set_ylabel(ylabel)
        axComb.set_title(f"{title} comparison of study areas".strip())
        axComb.legend()
        axComb.grid(True, zorder=0)

        filenameComb = f"ThalwegRegression_{fileTag}_{simhashCombined}_{centerOf}_comparison.png"
        figComb.savefig(savePath / filenameComb)
        plt.close(figComb)
        log.info(f"Saved combined {fileTag} regression plot as {savePath / filenameComb}")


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
    xFine = np.linspace(sharedMin, sharedMax, 300)

    if axis == "y":
        for i in range(len(edges) - 1):
            yLow, yHigh = edges[i], edges[i + 1]

            # only shade the region left of y = x,
            # i.e. between x = 0 and x = y
            yValues = np.linspace(yLow, yHigh, 100)

            for yValue in yValues:
                xRight = min(yValue, sharedMax)

                if xRight > sharedMin:
                    ax.fill_between(
                        [sharedMin, xRight],
                        yValue,
                        yValue,
                        color=colors[i],
                        alpha=0.15,
                        zorder=1,
                    )
    else:
        for i in range(len(edges) - 1):
            xLow, xHigh = edges[i], edges[i + 1]
            mask = (xFine >= xLow) & (xFine <= xHigh)
            xBand = xFine[mask]
            if xBand.size == 0:
                continue
            yUpper = np.clip(xBand, sharedMin, sharedMax)
            ax.fill_between(xBand, sharedMin, yUpper, color=colors[i], alpha=0.15, zorder=1)
