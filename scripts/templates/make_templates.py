#!/usr/bin/env python3
"""Step 07 — create the fit templates.

Fills the pass/fail histograms per (working point, pT slice, flavour,
systematic) from the BDT/NN-scored arrays and writes

    <outDir>/fit_templates_<TAGGER>.root

which the Combine fit (step 08, scripts/fit_combine/create_datacards.py) reads.

All systematics options (``--pdf-mode``, ``--hdamp-source``, ``--jes-scheme``)
must match those used in step 08 — they determine which histograms are written
here and which are read back there.

Example:
  python3 scripts/templates/make_templates.py \
      --taggers metadata/taggers_Summer24.json \
      --inDir  <scored-arrays> \
      --outDir output/fit_results/Summer24_2024 \
      --evtyield_yaml output/fit_results/Summer24_2024/eventyields_Summer24_2024.yaml \
      --pdf-mode split --jes-scheme reduced
"""
import sys

from sfb_template_lib import cli_main

if __name__ == "__main__":
    try:
        sys.exit(cli_main(
            description="Create b-tagging SF fit templates (step 07).",
            banner="Template creation (step 07)",
        ))
    except KeyboardInterrupt:
        sys.exit(1)
