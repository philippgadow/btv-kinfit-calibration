#!/usr/bin/env python3
"""Single source of truth for the pT slice binning of the kinematic-fit SF measurement.

The binning has to be identical in every stage of the pipeline — template
creation (``scripts/templates``), the HTCondor template workers, and all three Combine
scripts (``fit_combine``). 

Binning: 7 slices from 30 to 600 GeV.

Import as::

    from sfb_binning import SLICEBINS, SLICEVAR, slice_count

``SLICEBINS`` is the dict form keyed by slice variable (what ``scripts/templates``
uses); ``SLICEBINS_LIST`` is the plain list for the chosen slice variable (what
``fit_combine`` uses).
"""
import sys

SLICEVAR = "jetpt"
SLICEVARTITLES = {"jetpt": "Jet pT [GeV]"}

# Nominal binning: jets from 30 GeV.
# The 20-30 GeV region is NOT measured here; for the nominal flow it is
# extrapolated from the 30 GeV bin by csv2jsonpog.py --fill-20-30-from-30.
_SLICEBINS_NOMINAL = [
    (30, 50),
    (50, 70),
    (70, 100),
    (100, 140),
    (140, 200),
    (200, 300),
    (300, 600),
]

SLICEBINS = {SLICEVAR: _SLICEBINS_NOMINAL}
SLICEBINS_LIST = SLICEBINS[SLICEVAR]


def slice_count():
    """Number of pT slices for the active binning."""
    return len(SLICEBINS_LIST)


def describe():
    """One-line summary, for logging at the start of each stage."""
    lo = SLICEBINS_LIST[0][0]
    hi = SLICEBINS_LIST[-1][1]
    return (f"pT binning: {slice_count()} slices, "
            f"{lo}-{hi} GeV {SLICEBINS_LIST}")


if __name__ == "__main__":
    # `--count` prints just the number of slices, so shell scripts can size
    # their loops / cache checks from the same source as the Python code.
    if "--count" in sys.argv:
        print(slice_count())
    else:
        print(describe())
