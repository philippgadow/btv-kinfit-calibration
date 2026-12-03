# Combine fit (step 08)

All scripts are run by `08_run_fit_combine.sh` (HTCondor: `08a_submit_combine_condor.sh`),
in this order:

| Script | Purpose |
|---|---|
| `create_datacards.py` | template file → one datacard + shapes file per WP × pT slice; merges `c` + light into `nonb` |
| `sfb_model.py` | Combine physics model `SFbModel`: POI `SF_b`, links the pass and fail b yields |
| `run_combine_fit.py` | `text2workspace.py` + `combine` per bin; `--collect` merges the results into `combine_results.json` |
| `compute_syst_impacts.py` | per-systematic SF shifts (exclusive impacts) |
| `harvest_results.py` | results → pickle for `../sf_export/createSFbSummaryReport.py` |
| `plot_postfit.py` | pre-/post-fit data/MC plots (with `RUN_DIAGNOSTICS=true`) |

## Fit model in short

- Two categories per WP and pT slice: jets that **pass** and **fail** the working point.
- Processes:
  - `b` (signal);
  - `nonb` (c + light jets);
  - `minor` (non-tt̄ backgrounds, fixed).
- Total MC is normalised to data, with one factor shared by pass and fail.
- The b yield is scaled by `SF_b` in pass and by `(1 - SF_b·ε_b)/(1 - ε_b)` in fail, with
  ε_b the MC b-tagging efficiency. The total number of b jets stays fixed; the fit only moves
  them between pass and fail.
- With `FLOAT_NONB=true` (default), the `nonb` normalisation floats (`SF_nonb`).
- Systematics enter as shape variations of the templates.

More detail: `.claude/notes/fit_model.md` in the repository root.
