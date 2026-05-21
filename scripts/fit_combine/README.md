# CMS Combine fit for b-tagging SFs

This directory contains scripts to perform the b-tagging SF measurement
using CMS Combine instead of the custom RooFit fitter.

## Scripts

| Script | Purpose |
|---|---|
| `create_datacards.py` | Convert template ROOT file → Combine datacards + shapes |
| `sfb_model.py` | CMS Combine PhysicsModel defining SF_b as the POI |
| `run_combine_fit.py` | Run `combine` for all WP × pT bins, extract SF_b and stat uncertainty |
| `compute_syst_impacts.py` | Recompute per-syst SF impacts from shape templates (exclusive-impact method) |
| `harvest_results.py` | Collect results into pickle for `createSFbSummaryReport.py` |
| `reextract_results.py` | Utility: re-extract `result_*.json` from existing Combine ROOT files (e.g. after Condor jobs) |

## Fit model

The Combine fit mirrors the RooFit approach:

- **Categories**: `pass` and `fail` (per WP, per pT slice)
- **Processes**: `b` (signal) and `nonb` (c + other jets, merged)
- **Observable**: `kindisc` (kinematic discriminant), 30 bins in [-1, 5]
- **POI**: `SF_b` — b-tagging efficiency scale factor
- **Pass/fail linkage**: the fail-category b rate is constrained via
  `rateParam` formula: `r_fail = (1 - SF_b * ε_b^MC) / (1 - ε_b^MC)`
- **Shape systematics**: 11 nuisance parameters (pileup, JES, JER, mass,
  tune, hdamp, ISR, FSR, PDFαS, μR, μF) implemented as shape variations

### Systematic uncertainty method

The per-systematic SF impacts are computed with the **exclusive-impact** method:
all constrained nuisance parameters are frozen at nominal (θ = 0), the target NP
is set to ±1σ, and only SF_b is allowed to vary. This is implemented in two ways:

- In `run_combine_fit.py`: `--freezeParameters allConstrainedNuisances` + `--setParameters {np}=±1`
- In `compute_syst_impacts.py`: direct template substitution + pure-Python NLL minimisation
  (faster, no Combine needed, and produces identical results for shape-only systs)

Using the profiled-impact approach (freezing only the target NP) inflates the
uncertainties by up to 8× because other floating NPs absorb the Gaussian-penalty
shift from the frozen NP.

## Usage

```bash
bash 07_run_fit_combine.sh
```

This requires:
1. Templates already created (run `07_run_fit_roofit.sh` or `07a_submit_templates_condor.sh` first)
2. CMSSW + Combine available via CVMFS (auto-setup on first run in `cmssw_combine/`)
