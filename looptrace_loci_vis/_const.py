"""Plugin-wide constants"""

from enum import Enum

# Suffixes of the looptrace block folders holding the locus spot images and the QC
# pass/fail CSVs. looptrace spells the visualization block the US way since v0.27.0, and
# the British way before.
LOCUS_SPOT_VISUALISATION_BLOCK_SUFFIXES = (
    "_LOCUS_SPOT_VISUALIZATION",
    "_LOCUS_SPOT_VISUALISATION",
)
LOCUS_SPOT_QC_FILTERING_BLOCK_SUFFIX = "_LOCUS_SPOT_QC_FILTERING"


class PointColor(Enum):
    # See: https://davidmathlogic.com/colorblind/
    DEEP_SKY_BLUE = "#0C7BDC"
    GOLDENROD = "#FFC20A"
