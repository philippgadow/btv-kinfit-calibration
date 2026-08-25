#!/usr/bin/env python3
"""Step 08 (RooFit) — fit the templates produced by step 07.

Reads ``<outDir>/fit_templates_<TAGGER>.root`` and runs the custom RooFit
template fit (``TTbarSFbFitTools``), writing the per-working-point results to
``<outDir>/kindisc_<TAGGER>_fits.pck``.

This step does **not** create templates: run ``make_templates.py`` (step 07)
first. The systematics options (``--pdf-mode``, ``--hdamp-source``,
``--jes-scheme``) must match those used there.

The Combine fit is the alternative step-08 backend and consumes the very same
template file — see ``scripts/fit_combine/``.

Example:
  python3 scripts/fit_roofit/run_roofit_fit.py \
      --taggers metadata/taggers_Summer24.json \
      --outDir output/fit_results/Summer24_2024 \
      --lumi 109634 --pdf-mode split --jes-scheme reduced
"""
import sys

from sfb_template_lib import cli_main

if __name__ == "__main__":
    try:
        sys.exit(cli_main(
            do_templates=False,
            do_fit=True,
            description="Run the RooFit b-tagging SF template fit (step 08).",
            banner="RooFit fit (step 08)",
        ))
    except KeyboardInterrupt:
        sys.exit(1)
