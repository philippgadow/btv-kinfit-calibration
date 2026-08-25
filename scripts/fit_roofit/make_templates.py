#!/usr/bin/env python3
"""Step 07 — create the fit templates (no fit).

Fills the pass/fail histograms per (working point, pT slice, flavour,
systematic) from the BDT-applied arrays and writes

    <outDir>/fit_templates_<TAGGER>.root

That file is the single, fit-method-independent input consumed by step 08,
either by the RooFit fit (``run_roofit_fit.py``) or by the Combine fit
(``scripts/fit_combine/create_datacards.py``).

All systematics options (``--pdf-mode``, ``--hdamp-source``, ``--jes-scheme``)
must match those used in step 08 — they determine which histograms are written
here and which are read back there.

Example:
  python3 scripts/fit_roofit/make_templates.py \
      --taggers metadata/taggers_Summer24.json \
      --inDir  <bdt-arrays> \
      --outDir output/fit_results/Summer24_2024 \
      --evtyield_yaml output/fit_results/Summer24_2024/eventyields_Summer24_2024.yaml \
      --pdf-mode split --jes-scheme reduced
"""
import sys

from sfb_template_lib import cli_main

if __name__ == "__main__":
    try:
        sys.exit(cli_main(
            do_templates=True,
            do_fit=False,
            description="Create b-tagging SF fit templates (step 07).",
            banner="Template creation (step 07)",
        ))
    except KeyboardInterrupt:
        sys.exit(1)
