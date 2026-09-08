# CMS Combine fit for b-tagging SFs

This directory contains scripts to perform the b-tagging SF measurement
using CMS Combine instead of the custom RooFit fitter.

## Scripts

Listed in the order they run in the pipeline. All are driven by
`08_run_fit_combine.sh` (and its HTCondor variant `08a_submit_combine_condor.sh`).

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
- **Processes**: `b` (signal), `nonb` (c + other jets, merged) and — with
  `--include-minor` — `minor` (non-tt̄ MC: single top, diboson, semileptonic tt̄)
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
- **Minor (non-tt̄) background**: enabled with `create_datacards.py --include-minor`
  (driver flag `INCLUDE_MINOR=true`). It enters as a third, **fixed** process:
  - its normalisation relative to tt̄, `s_m = (xsec_m/sumw_m)/(xsec_tt/sumw_tt)`, is
    already baked into the templates by step 07, so **no**
    normalisation step runs in this flow (`compute_minor_norm.py` is not used here)
  - **nominal-only**: no shape systematics (every `shape` line carries `-` for
    `minor`), matching the RooFit fitter, which reads the nominal minor template
    under every systematic variation
  - **no rateParam**: `SF_nonb` names `nonb` explicitly, so `--float-nonb` does *not*
    scale minor. Its normalisation is an external cross-section constraint and must
    stay fixed — this is why minor is a separate process rather than being merged
    into `nonb`
  - the `SFbModel` physics model needs no change: `getYieldScale` returns `1` for
    any process other than `b`
  - it **is** included in the global data/MC normalisation factor, and is
    **excluded** from the MC b-efficiency `ε_b^MC` (it is not b-signal)
  - if the template file contains no `minor_*` histograms (e.g. one produced before
    minor support), the datacard step warns once and falls back to a tt̄-only fit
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

`compute_syst_impacts.py` rebuilds the likelihood itself and **overwrites**
`syst_shifts` in `combine_results.json`, which feeds the final POG JSON — so its model
must match `create_datacards.py`. The minor background therefore enters its NLL as a
fixed additive term (no `SF_b` dependence, same template for the up and down
variations). If minor is present in the shapes but missing from the NLL, the impacts
are silently wrong; the existing `py-nominal vs stored` warning is the tripwire.

## Usage

```bash
bash 07_make_templates.sh    # once: build the templates (step 07)
bash 08_run_fit_combine.sh   # then: fit them with Combine (step 08)
```

Campaign, tagger and options (`HDAMP_SOURCE`, `PDF_MODE`, `JES_SCHEME`,
`RUN_DIAGNOSTICS`, `USE_HTCONDOR`, `FLOAT_NONB`, `INCLUDE_MINOR`) are set at the top
of the driver script. By default `USE_HTCONDOR=true`, so the fit step is delegated to
`08a_submit_combine_condor.sh` (one job per WP × pT bin).

The Combine-specific outputs (datacards, fits, condor jobs and scale factors)
are written under `output/.../<TAGGER>[_floatnonb][_minor]`, i.e. `FLOAT_NONB=true`
and `INCLUDE_MINOR=true` runs each land in a separate tree (composing to
`_floatnonb_minor`) and never overwrite the default outputs. This also means
minor and non-minor datacards cannot be served from each other's cache. The
step-07 templates are read-only inputs.

> **Note:** datacards and per-bin fit results are cached and skipped if they
> already exist. `FLOAT_NONB` is encoded in the output path, but other options
> (`HDAMP_SOURCE`, `PDF_MODE`, `JES_SCHEME`) are not — after changing one of
> those, clear the affected `output/combine_datacards/...` and
> `output/combine_fits/...` directories (or use a fresh output path) so they are
> regenerated.

This requires:
1. Templates already created by step 07 (`07_make_templates.sh` /
   `07a_submit_templates_condor.sh`), i.e. the file
   `output/fit_results/<CAMPAIGN>_<YEAR>/fit_templates_<TAGGER_KEY>.root`.
   `INCLUDE_MINOR=true` additionally requires that step 07 was run with
   `INCLUDE_MINOR=true`, so that it contains `minor_*` histograms;
   older files degrade to a tt̄-only fit with a warning
2. CMSSW + Combine available via CVMFS (auto-setup on first run in `cmssw_combine/`)
