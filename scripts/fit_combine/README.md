# CMS Combine fit for b-tagging SFs

This directory contains scripts to perform the b-tagging SF measurement
using CMS Combine instead of the custom RooFit fitter.

## Scripts

Listed in the order they run in the pipeline. All are driven by
`07_run_fit_combine.sh` (and its HTCondor variant `07a_submit_combine_condor.sh`).

| Script | Purpose |
|---|---|
| `create_datacards.py` | Convert the template ROOT file → Combine datacards + shape ROOT files (one per WP × pT slice), merging `c`+`other` into `nonb` |
| `sfb_model.py` | Custom Combine `PhysicsModel` (`SFbModel`) defining `SF_b` as the POI and the pass/fail linkage; loaded via `text2workspace.py -P sfb_model:SFbModel` |
| `run_combine_fit.py` | Build the workspace and run `combine` for all (or one `--wp/--islice`) WP × pT bins; `--collect` merges per-bin `result_*.json` into `combine_results.json` |
| `compute_syst_impacts.py` | Recompute per-syst SF impacts from shape templates (exclusive-impact method) |
| `harvest_results.py` | Collect results into the pickle format consumed by `fit_roofit/createSFbSummaryReport.py` |

The final SF report, POG JSON and plots are produced by scripts in
`../fit_roofit/` (`createSFbSummaryReport.py`, `csv2jsonpog.py`,
`plot_sf_from_json.py`), invoked automatically by the driver script.

## Fit model

The Combine fit mirrors the RooFit approach:

- **Categories**: `pass` and `fail` (per WP, per pT slice)
- **Processes**: `b` (signal) and `nonb` (c + other jets, merged)
- **Observable**: `kindisc` (kinematic discriminant); binning taken from the
  input template histograms
- **POI**: `SF_b` — b-tagging efficiency scale factor
- **Pass/fail linkage**: implemented in the custom `SFbModel` physics model
  (`getYieldScale`). The b yield is scaled by `SF_b` in the pass category and by
  `SF_b_fail = (1 - SF_b * ε_b^MC) / (1 - ε_b^MC)` in the fail category; `nonb`
  is unscaled
- **Non-b normalisation**: fixed to MC by default. With `create_datacards.py
  --float-nonb` (driver flag `FLOAT_NONB=true`) a single shared `SF_nonb`
  `rateParam` is added across the pass and fail categories, letting the total
  non-b normalisation float freely (its best-fit value is tracked and stored in
  the per-bin result JSON as `sf_nonb`). Useful for testing the loose-WP bias
  that the fixed non-b introduces
- **Shape systematics**: implemented as shape variations from alternative
  templates and configurable via CLI flags on `create_datacards.py`:
  - base set: `pileup`, `jer`, `mass`, `tune`, `isrDef`, `fsrDef`, `muR`, `muF`,
    `toppt`, `bfragBL`, `bfragPeterson`, `bdecay`, `cfragBL`, `cfragPeterson`,
    `cdecay`
  - `hdamp` (`--hdamp-source sample|weight`)
  - PDF: `--pdf-mode combined` (single `PDFaS`) or `split` (`PDF` + `aS`)
  - JES: `--jes-scheme total` (single `jes`) or `reduced` (per-source nuisances
    discovered dynamically from the template histograms)

### Systematic uncertainty method

The per-systematic SF impacts are computed with the **exclusive-impact** method:
all constrained nuisance parameters are frozen at nominal (θ = 0), the target NP
is set to ±1σ, and only SF_b is allowed to vary. This is implemented in two ways:

- In `run_combine_fit.py`: `--freezeParameters allConstrainedNuisances` + `--setParameters {np}=±1`
- In `compute_syst_impacts.py`: direct template substitution + pure-Python NLL minimisation
  (faster, no Combine needed, and produces identical results for shape-only systs)

## Usage

```bash
bash 07_run_fit_combine.sh
```

Campaign, tagger and options (`HDAMP_SOURCE`, `PDF_MODE`, `JES_SCHEME`,
`RUN_DIAGNOSTICS`, `USE_HTCONDOR`, `FLOAT_NONB`) are set at the top of the driver
script. By default `USE_HTCONDOR=true`, so the fit step is delegated to
`07a_submit_combine_condor.sh` (one job per WP × pT bin).

The Combine-specific outputs (datacards, fits, condor jobs and scale factors)
are written under `output/.../<TAGGER>[_floatnonb]`, i.e. `FLOAT_NONB=true`
runs land in a separate `_floatnonb` tree and never overwrite the default
fixed-non-b outputs. The shared RooFit templates are read-only inputs.

> **Note:** datacards and per-bin fit results are cached and skipped if they
> already exist. `FLOAT_NONB` is encoded in the output path, but other options
> (`HDAMP_SOURCE`, `PDF_MODE`, `JES_SCHEME`) are not — after changing one of
> those, clear the affected `output/combine_datacards/...` and
> `output/combine_fits/...` directories (or use a fresh output path) so they are
> regenerated.

This requires:
1. Templates already created via the RooFit flow (`07_run_fit_roofit.sh` /
   `07a_submit_templates_condor.sh`), i.e. the file
   `output/fit_results/<CAMPAIGN>_<YEAR>/fit_templates_<TAGGER_KEY>.root`
2. CMSSW + Combine available via CVMFS (auto-setup on first run in `cmssw_combine/`)
