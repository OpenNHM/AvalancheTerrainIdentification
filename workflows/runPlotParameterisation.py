"""
runscript to run the plots with the actual configuration
"""

import numpy as np
import os
import pathlib

import avaframe.in3Utils.cfgUtils as cfgUtils
from avaframe.in3Utils import logUtils

import modules
import modules.mod01Plots.out1SizeParameter as sizePlots
import modules.mod2Mobility.compParams as compParams

def runAndSavePlots(savePlotPath=""):
    """
    run and save plots to control config parameters
    """

    cfg = cfgUtils.getModuleConfig(compParams)
    cfgSize = cfg["avaSIZE"]
    cfgPlot = cfg["PLOT"]

    if savePlotPath == "":

        modPath = pathlib.Path(modules.__file__).resolve().parent
        cfgNameFile = modPath.parent / "atiCfg.ini"
        cfgMain = cfgUtils.getGeneralConfig(nameFile=cfgNameFile)
        avaDir = cfgMain["MAIN"]["avalancheDirectory"]

        plotPath = f"{avaDir}/Outputs/plotParameterization"
        if os.path.isdir(plotPath) == False:
            os.makedirs(plotPath)
    else:
        plotPath = savePlotPath

    logName = "runPlotParameterisation"
    # Start logging
    log = logUtils.initiateLogger(plotPath, logName)
    log.info("MAIN SCRIPT")
    log.info("Current avalanche directory: %s", plotPath)

    if cfgPlot.getfloat("elevationMin") != cfgPlot.getfloat("elevationMax"):
        elevation = np.linspace(
            cfgPlot.getfloat("elevationMin"), cfgPlot.getfloat("elevationMax"), 20
        )
    else:
        elevation = cfgPlot.getfloat("elevationMin")

    if cfgPlot.getfloat("ARelMin") != cfgPlot.getfloat("ARelMax"):
        ARel = np.linspace(cfgPlot.getfloat("ARelMin"), cfgPlot.getfloat("ARelMax"), 20)
        elevation = cfgPlot.getfloat("elevationMin")
    else:
        ARel = cfgPlot.getfloat("ARelMin")

    if ARel is not None:
        crossplot = sizePlots.plotCrossCheck(cfgSize, ARel=ARel, elevation=elevation)
        for xVariable in ["size", "Vrel", "elevation"]:
            if type(elevation) == float and xVariable == "elevation":
                continue
            summarizeplot = sizePlots.plotSizeToPArameters(
                cfgSize,
                ARel=ARel,
                elevation=elevation,
                expBool=cfgPlot.getboolean("plotExponent"),
                xAxis=xVariable,
            )
            summarizeplot.savefig(
                f"{plotPath}/parameters_{xVariable}.png", bbox_inches="tight"
            )
    else:
        crossplot = sizePlots.plotCrossCheck(cfgSize, elevation=elevation)
        for xVariable in ["size", "Vrel", "elevation"]:
            if type(elevation) == float and xVariable == "elevation":
                continue
            summarizeplot = sizePlots.plotSizeToPArameters(
                cfgSize,
                elevation=elevation,
                expBool=cfgPlot.getboolean("plotExponent"),
                xAxis=xVariable,
            )
            summarizeplot.savefig(
                f"{plotPath}/parameters_{xVariable}.png", bbox_inches="tight"
            )

    ARelMin = cfgPlot.getfloat("ARelMin")
    ARelMax = cfgPlot.getfloat("ARelMax")
    if ARelMin >= ARelMax:
        ARelMin, ARelMax = 100, 500000
    # log x axis: logarithmically spaced areas, so that small areas are resolved as well
    logX = cfgPlot.getboolean("logXAxis", fallback=False)
    if logX:
        ARelRange = np.logspace(np.log10(ARelMin), np.log10(ARelMax), 200)
    else:
        ARelRange = np.linspace(ARelMin, ARelMax, 200)
    alphaUmaxPlot = sizePlots.plotAlphaUmaxVsVRel(
        cfgSize, ARel=ARelRange, elevation=cfgPlot.getfloat("elevationMin"), logX=logX
    )
    alphaUmaxPlot.savefig(f"{plotPath}/alphaUmaxVsVRel.png", bbox_inches="tight")
    log.info(f"Saved plot: {plotPath}/alphaUmaxVsVRel.png")

    alphaUmaxARelPlot = sizePlots.plotAlphaUmaxVsARel(
        cfgSize,
        ARel=ARelRange,
        elevation=cfgPlot.getfloat("elevationMin"),
        thicknesses=[0.5, 1.0, 1.5, 2.0],
        logX=logX,
    )
    alphaUmaxARelPlot.savefig(f"{plotPath}/alphaUmaxVsARel.png", bbox_inches="tight")
    log.info(f"Saved plot: {plotPath}/alphaUmaxVsARel.png")

    muxi = sizePlots.plotMuXi(cfgSize, cfgPlot)
    muxi.savefig(f"{plotPath}/muxi.png")
    crossplot.savefig(f"{plotPath}/sizeCrossCheck.png")

    print(f"Saved plot: {plotPath}/sizeCrossCheck.png")

    # fig = sizePlots.plotDataExample()
    # fig.savefig(f'{plotPath}/test.png')


if __name__ == "__main__":
    runAndSavePlots()
