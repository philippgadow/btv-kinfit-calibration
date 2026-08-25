#!/usr/bin/env python3
"""Single source of truth for the pT slice binning of the kinematic-fit SF measurement.

The binning has to be identical in every stage of the pipeline — template
creation (``fit_roofit``), the HTCondor template workers, and all three Combine
scripts (``fit_combine``). It used to be copy-pasted into five files, which made
a low-pT run silently impossible: the workflow selected jets from 15 GeV but
every downstream ``SLICEBINS`` still started at 30 GeV, so those jets matched no
slice and were dropped without warning.

Two binnings are provided:

* nominal   : 30 -> 600 GeV
* low-pT    : adds (15, 20) and (20, 30) below the nominal range

Selection is via the ``LOWPT`` environment variable, mirroring how
``INCLUDE_MINOR`` is handled elsewhere, so the shell driver stays the single
place a user flips the switch:

    LOWPT=true bash 07_make_templates.sh

Import as::

    from sfb_binning import SLICEBINS, SLICEVAR, LOWPT, slice_count

``SLICEBINS`` is the dict form keyed by slice variable (what ``fit_roofit``
uses); ``SLICEBINS_LIST`` is the plain list for the chosen slice variable (what
``fit_combine`` uses).

NOTE: changing the binning invalidates existing templates and datacards — the
histogram names carry the slice index (``b_pass1_slice0``), so a template built
with one binning cannot be read with another. Rerun step 07 after any change.
"""
import os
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

# Low-pT binning: two extra measured bins below 30 GeV. Requires arrays produced
# by step 03 with SELECTION_MODIFIER="lowpt", which lowers the jet threshold in
# the workflow from 30 to 15 GeV. With this binning the 20-30 GeV bin is
# measured, so the --fill-20-30-from-30 extrapolation must NOT be applied.
_SLICEBINS_LOWPT = [
    (15, 20),
    (20, 30),
] + _SLICEBINS_NOMINAL


def _env_true(name):
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")


LOWPT = _env_true("LOWPT")

SLICEBINS = {SLICEVAR: _SLICEBINS_LOWPT if LOWPT else _SLICEBINS_NOMINAL}
SLICEBINS_LIST = SLICEBINS[SLICEVAR]


def slice_count():
    """Number of pT slices for the active binning."""
    return len(SLICEBINS_LIST)


def describe():
    """One-line summary, for logging at the start of each stage."""
    mode = "low-pT" if LOWPT else "nominal"
    lo = SLICEBINS_LIST[0][0]
    hi = SLICEBINS_LIST[-1][1]
    return (f"pT binning: {mode}, {slice_count()} slices, "
            f"{lo}-{hi} GeV {SLICEBINS_LIST}")


if __name__ == "__main__":
    # `--count` prints just the number of slices, so shell scripts can size
    # their loops / cache checks from the same source as the Python code.
    if "--count" in sys.argv:
        print(slice_count())
    else:
        print(describe())
