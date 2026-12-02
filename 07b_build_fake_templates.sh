#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────
# 07b_build_fake_templates.sh
#
# Build the data-driven fake-lepton template from the same-sign (SS) control
# region, for the low-pT slices only.
#
# Prerequisites (produced by the same-sign variant of steps 03 and 06):
#   1. SS arrays        -- step 03 with SELECTION_MODIFIER="lowpt_samesign"
#   2. BDT-scored SS    -- step 06's apply_kin_bdt.py run over those arrays
#
# The normalisation is pure bookkeeping: each prompt-MC sample is scaled by its
# own xsec*lumi/sumw, with xsec from the BTVNanoCommissioning xsection database
# and sumw summed from the TotalEventWeight trees. Nothing is fitted and nothing
# is calibrated against a post-global_sf yield, so re-running reproduces the
# templates exactly.
#
# Usage:
#   LOWPT=true bash 07b_build_fake_templates.sh
# ─────────────────────────────────────────────────────────────────────────
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

CAMPAIGN=${CAMPAIGN:-Summer24}
YEAR=${YEAR:-2024}
LUMI=${LUMI:-109634}
TAGGER_KEY=${TAGGER_KEY:-btagUParTAK4B}
TAGGER_JSON=${TAGGER_JSON:-metadata/taggers_${CAMPAIGN}.json}

# OS/SS transfer factor. Fake leptons carry no charge correlation, so R=1 is the
# natural starting point; vary it to size the systematic.
TRANSFER_FACTOR=${TRANSFER_FACTOR:-1.0}

export LOWPT=${LOWPT:-true}

source 000_common.sh

SS_BASE=${SS_BASE:-${BASEDIR}/arrays_lowpt_samesign}
# Same-sign scores and the output follow KINDISC_MODEL (000_common.sh): the NN
# chain reads ss_bdt_nn/ and writes to <campaign>_<year>_nn_lowpt/.
SS_BDT_DATA=${SS_BDT_DATA:-${BASEDIR}/ss_bdt${KINDISC_TAG}/data}
SS_BDT_MC=${SS_BDT_MC:-${BASEDIR}/ss_bdt${KINDISC_TAG}/mc}
OUTFILE=${OUTFILE:-output/fit_results/${CAMPAIGN}_${YEAR}${KINDISC_TAG}_lowpt/fake_templates_${TAGGER_KEY}.root}

XSEC_DIR=BTVNanoCommissioning/src/BTVNanoCommissioning/helpers
LCG_SETUP=/cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/setup.sh
LCG_PY=/cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/bin/python3

for d in "$SS_BASE" "$SS_BDT_DATA" "$SS_BDT_MC"; do
  [[ -d "$d" ]] || { echo "ERROR: missing input directory: $d" >&2; exit 1; }
done
mkdir -p "$(dirname "$OUTFILE")"

# SAMPLE=path pairs. The sample name must match the xsection database, so it is
# taken from the filename and mapped where the BDT output was named differently.
declare -A SEEN_SAMPLES=()
MC_ARGS=()
for f in "$SS_BDT_MC"/*_BDT.root; do
  [[ -e "$f" ]] || continue
  n=$(basename "$f" | sed 's/_BDT\.root$//')
  # No name aliasing: step 06a names each output after its sample directory, so
  # the basename already matches the xsection database. An alias here would let
  # a stale hand-made file collapse onto a real sample's name and double-count
  # it in the prompt subtraction -- silently, since both entries look valid.
  if [[ -n "${SEEN_SAMPLES[$n]:-}" ]]; then
    echo "ERROR: duplicate prompt sample '$n' (${SEEN_SAMPLES[$n]} and $f)." >&2
    echo "       Remove the stale file; double-counting would inflate the" >&2
    echo "       prompt subtraction and shrink the fake estimate." >&2
    exit 1
  fi
  SEEN_SAMPLES[$n]="$f"
  MC_ARGS+=("${n}=${f}")
done
(( ${#MC_ARGS[@]} > 0 )) || { echo "ERROR: no BDT-scored SS MC in $SS_BDT_MC" >&2; exit 1; }

echo "══════════════════════════════════════════════════════════════"
echo " Building fake templates (R=${TRANSFER_FACTOR}, ${#MC_ARGS[@]} prompt samples)"
echo "══════════════════════════════════════════════════════════════"
(
  unset PYTHONHOME PYTHONPATH LD_LIBRARY_PATH ROOTSYS
  export PATH=/usr/bin:/bin
  set +u; source "$LCG_SETUP"; set -u
  "$LCG_PY" scripts/fit_combine/build_fake_templates.py \
    --ss-data "$SS_BDT_DATA" \
    --ss-mc "${MC_ARGS[@]}" \
    --ss-mc-arrays "$SS_BASE" \
    --xsection "$XSEC_DIR/xsection.py" "$XSEC_DIR/xsection_13TeV.py" \
    --lumi "$LUMI" \
    --tagger-json "$TAGGER_JSON" --tagger-key "$TAGGER_KEY" \
    --transfer-factor "$TRANSFER_FACTOR" \
    -o "$OUTFILE"
)
echo ""
echo "  Fake templates: $OUTFILE"
echo "  Use them with:  FAKE_FILE=$OUTFILE LOWPT=true KINDISC_MODEL=${KINDISC_MODEL} bash 08_run_fit_combine.sh"
