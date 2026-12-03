# SFb-ttkinFit (bachelor branch)

Measurement of b-tagging scale factors (SF_b) with the kinematic method in
dileptonic (e-mu) tt̄ events.

This branch is a reduced version of the full analysis:

- **Campaign:** 2024 data and Summer24 MC (`Summer24`, 2024, 109.6 fb⁻¹) only
- **Tagger:** UParTAK4 b-tagging (`btagUParTAK4B`), working points L, M, T, XT, XXT
  (`metadata/taggers_Summer24.json`)
- **Kinematic discriminant (`kindisc`):** XGBoost BDT, or alternatively a per-jet NN (ONNX)
- **Fit:** CMS Combine

## Idea of the method

In dileptonic tt̄ events, two of the jets are (almost always) b jets from the top
decays. A kinematic discriminant (`kindisc`) built from jet and lepton kinematics
only — never from b-tagging information — separates b jets from other jets. For
every b-tagging working point and jet-pT bin, the `kindisc` distributions of jets
that **pass** and **fail** the working point are fitted with b and non-b templates
from simulation. The ratio of the fitted b-tagging efficiency in data to the one in
simulation is the scale factor SF_b.

## Installation

```bash
git clone -b bachelor https://github.com/philippgadow/btv-kinfit-calibration.git sfb-ttkinfit
cd sfb-ttkinfit/
git clone https://github.com/cms-btv-pog/BTVNanoCommissioning.git
```

Create a conda environment called `btv_coffea` (see
`BTVNanoCommissioning/README.md`), with Miniforge installed either in `~/miniforge3`
or in `/data/dust/user/$USER/miniforge3`. Then, in every new shell:

```bash
source 00_activate_env.sh     # set MINIFORGE=<path> if miniforge is elsewhere
```

## Steps

Run the scripts in the order of their numbers, from this directory. Scripts with
an `a` suffix are the HTCondor helpers of the step with the same number; they are
called automatically and do not need to be run by hand.

| Step | Script | What it does | Output |
|---|---|---|---|
| 00 | `00_activate_env.sh` | activate conda env, install packages | |
| 01 | `01_run_localtest.sh` | quick local test on two files | `BTVNanoCommissioning/hists_*`, arrays |
| 02 | `02_run_sf_ttbar_kin_runner.sh` | full event selection on HTCondor, writes per-event arrays | `arrays/` |
| 03 | `03_plot_sf_ttbar_kin.sh` | data/MC plots of the input variables | `output/plots/` |
| 04 | `04_train_bdt_xgboost.sh` | train the XGBoost BDT on tt̄ MC | `bdt/Summer24_xgboost/` |
| 05 | `05_apply_bdt_xgboost.sh` (+`05a`) | add `kindisc` to all samples | `arrays_bdt/Summer24_2024_xgboost/` |
| 05 | `05_apply_nn_onnx.sh` (+`05a`) | same, with the NN instead of the BDT | `arrays_bdt/Summer24_2024_nn/` |
| 06 | `06_make_templates.sh` (+`06a`) | fill pass/fail `kindisc` templates | `output/fit_results/Summer24_2024/` |
| 07 | `07_plot_templates.sh` | data/MC plots of `kindisc` (pre-fit) | `output/plots/kindisc_datamc/` |
| 08 | `08_run_fit_combine.sh` (+`08a`) | Combine fit, SF tables, POG JSON, plots | `output/scale_factors/Summer24_2024/` |

`arrays/`, `arrays_bdt/` and `bdt/` are relative to `BASEDIR`, which is set in
`000_common.sh`: `/data/dust/user/$USER/btv/phys_btag/sfb-ttkinfit`. `output/`
is inside this directory.

```bash
source 00_activate_env.sh
bash 01_run_localtest.sh
bash 02_run_sf_ttbar_kin_runner.sh
bash 03_plot_sf_ttbar_kin.sh          # TEST=1 to plot the step-01 output
bash 04_train_bdt_xgboost.sh
bash 05_apply_bdt_xgboost.sh
bash 06_make_templates.sh
bash 07_plot_templates.sh
bash 08_run_fit_combine.sh
```

### 01. Local test

Runs the `sf_ttdilep_kin` workflow on one data and one tt̄ file
(`metadata/test_sfbttkinfit_Summer24.json`, max 10 chunks, 4 local workers). Use it
to check that the environment works before submitting anything.

### 02. Event selection and arrays

Runs the `sf_ttdilep_kin` workflow of BTVNanoCommissioning on HTCondor (Dask) for the
samples in `metadata/Summer24/`:

| Toggle | Sample list | Content |
|---|---|---|
| `RUN_DATA` | `data_Summer24_2024_sf_ttdilep_kin.json` | MuonEG 2024C–I |
| `RUN_MC` | `MC_Summer24_2024_sf_ttdilep_kin.json` | tt̄ → 2ℓ2ν (with tt̄ reweighting) |
| `RUN_MINOR_MC` | `minor_MC_..._sf_ttdilep_kin.json` | single top, diboson, semileptonic tt̄ |
| `RUN_SYST_MC` | `syst_MC_..._sf_ttdilep_kin.json` | alternative tt̄ (tune, top mass, hdamp) |

`--isSyst` controls the systematic variations (JES/JER, ...) written for MC:
`False` gives nominal only, which is enough for BDT/NN training, while the full fit needs
the variations (`--isSyst=all`).

The sample JSONs point directly to files on `/pnfs/desy.de/cms/tier2/...`, so no grid
proxy is needed to read them at DESY.

The arrays are written to `/data/dust/user/$USER/btv/phys_btag/sfb-ttkinfit/arrays/`.
Besides the BDT features, the arrays contain the NN inputs: `jetphi`, `jetmass`, the two leptons
`lep_{pt,eta,phi,mass,pdgId,charge}` (leading first) and `met_pt`/`met_phi`.

### 03. Control plots

Data/MC comparisons of the input variables from the coffea histograms of step 02
(`TEST=1`: from step 01). `INCLUDE_MINOR=true` adds the minor backgrounds.

The integrated luminosity of the processed data can be checked with
`BTVNanoCommissioning/scripts/dump_processed.py` (command in the script header). If it
crashes, run brilcalc by hand on the JSON it wrote:

```bash
source /cvmfs/cms-bril.cern.ch/cms-lumi-pog/brilws-docker/brilws-env
brilcalc lumi --normtag /cvmfs/cms-bril.cern.ch/cms-lumi-pog/Normtags/normtag_BRIL.json -c web -i sfb_lumi.json
```

### 04. BDT training

Trains XGBoost classifiers (b vs non-b jet) on the nominal tt̄ arrays, separately
for leading, subleading and other jets, and for the two event-number parities
(each event is later scored by the model that did *not* see it). Evaluation metrics and
plots are written next to the models. Extra options are passed through, e.g.
`bash 04_train_bdt_xgboost.sh --skip-existing` to resume.

### 05. Apply the discriminant

Adds the `kindisc` branch (in [-1, 1]) to every sample: data, nominal tt̄, its
JES/JER/UES/lepton variations, the alternative tt̄ samples and, if present, the minor
backgrounds. There is one script per model: `05_apply_bdt_xgboost.sh` (BDT) and
`05_apply_nn_onnx.sh` (NN, below). Both run as HTCondor jobs by default, through the shared,
model-agnostic `05a_submit_kindisc_condor.sh`; `USE_HTCONDOR=false NJOBS=4` runs locally.

#### NN instead of the BDT (`05_apply_nn_onnx.sh`)

`kindisc` can instead come from the per-jet NN of
[`kinfit_nn_training`](https://github.com/philippgadow/btv-kinfit-nntraining/tree/master), exported to ONNX **with the input
standardisation included**:

```bash
git clone git@github.com:philippgadow/btv-kinfit-nntraining.git
cd kinfit_nn_training
python export_onnx.py runs/<split0>/best.pt model_split0.onnx
python export_onnx.py runs/<split1>/best.pt model_split1.onnx

mv model*.onnx ../

bash 05_apply_nn_onnx.sh
KINDISC_MODEL=nn bash 06_make_templates.sh
KINDISC_MODEL=nn bash 07_plot_templates.sh
KINDISC_MODEL=nn bash 08_run_fit_combine.sh
```

With `model_split0.onnx` and `model_split1.onnx` in this directory, each event is scored by
the model trained on the other parity. With a single `model.onnx`, all events are scored by
it, and a warning is printed. `NN_MODEL="a.onnx [b.onnx]"` selects other files.

The NN scores go to `arrays_bdt/Summer24_2024_nn/`. For steps 06–08, `KINDISC_MODEL=nn`
(default `xgboost`, defined in `000_common.sh`) selects those arrays and adds `_nn` to every
output, so the NN chain never overwrites the BDT chain.

### 06. Templates

Fills, for every working point and pT slice (30–600 GeV, 7 slices, `scripts/sfb_binning.py`),
the `kindisc` histograms of passing and failing jets per flavour (b, c, light) and per
systematic variation, and writes

```
output/fit_results/Summer24_2024[_nn]/fit_templates_btagUParTAK4B.root
```

Options at the top of the script:

- `USE_HTCONDOR=true` (default): split the work into HTCondor jobs
  (`06a_submit_templates_condor.sh`) and merge them, which takes about 20 minutes. `false` runs
  serially, which takes hours.
- `JES_SCHEME` (`reduced`|`total`) and `PDF_MODE` (`split`|`combined`) select the systematic
  variations.
- `INCLUDE_MINOR=true`: minor backgrounds enter as a fixed template, normalised to tt̄ by cross
  section (`scripts/templates/compute_minor_norm.py`).

The event-weight sums needed for the normalisation are read from the directories in
`my_config.yaml`. Its paths use `${BASEDIR_ARRAYS}`, so they follow the user running the step.

### 07. Data/MC plots of the discriminant

Draws the templates of step 06 before the fit (`scripts/templates/plot_templates.py`):

- `kindisc_inclusive_slice<i>`: all selected jets in pT slice *i*, no b-tagging requirement
- `kindisc_<WP>_slice<i>`: jets that pass (left) and fail (right) the working point. The x axis
  shows the discriminant in three blocks for events with 2, 3 and ≥ 4 jets, exactly as it
  enters the fit.

The MC is stacked by jet flavour (b, c, light) plus the minor backgrounds. As in the fit, the total
MC is normalised to data with one factor per working point and pT slice, common to pass and fail.
The pass/fail split therefore shows the simulation's prediction, which the fit corrects with SF_b.

The hatched band shows the shape systematics. Each variation of the total MC is normalised to the
nominal total, the larger of up/down is taken, and the systematics are added in quadrature. The band
is dominated by the hdamp, top-mass and tune variations.

Output goes to `output/plots/kindisc_datamc/Summer24_2024[_nn]/`: one PNG per plot and one multi-page
PDF per working point. It takes a few minutes. Use `KINDISC_MODEL=nn` for the NN templates.

### 08. Combine fit

Builds one datacard per working point × pT slice (`scripts/fit_combine/create_datacards.py`).
It fits SF_b with Combine (on HTCondor by default) and collects the results. It then writes:

- the SF summary (`scripts/sf_export/createSFbSummaryReport.py`);
- the correctionlib/POG JSON (`scripts/sf_export/csv2jsonpog.py`);
- SF plots, plus pre-/post-fit plots with `RUN_DIAGNOSTICS=true`.

Results go to:

```
output/scale_factors/Summer24_2024[_nn]/UParTAK4B_combine_floatnonb_minor/
```

The CMSSW area with Combine is set up automatically in `cmssw_combine/` on the first run.
`JES_SCHEME`, `PDF_MODE` and `INCLUDE_MINOR` must match step 06. `FLOAT_NONB=true`
(default) lets the non-b normalisation float.

More details on the fit model: [`scripts/fit_combine/README.md`](scripts/fit_combine/README.md).

Compare two SF results, for example BDT vs NN:

```bash
python3 scripts/compare_sf.py --new <nn json> --ref <bdt json> \
    --new-label NN --ref-label BDT --outdir output/sf_comparison/nn_vs_bdt
```

## Code layout

```
000_common.sh            paths (BASEDIR ...) and the KINDISC_MODEL switch
0N_*.sh                  the steps
metadata/                Summer24 sample lists, test files, tagger working points
my_config.yaml           directories for the event-weight sums (step 06)
scripts/bdt_xgboost/     BDT training, evaluation, application
scripts/nn_onnx/         NN (ONNX) application
scripts/templates/       template creation (serial and HTCondor worker), data/MC plots
scripts/fit_combine/     datacards, Combine fit, result harvesting, post-fit plots
scripts/sf_export/       SF summary, POG JSON, SF plots
scripts/sfb_binning.py   pT slice binning shared by all stages
```
