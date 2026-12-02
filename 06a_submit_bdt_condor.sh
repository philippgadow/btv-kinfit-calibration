#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────
# 06a_submit_bdt_condor.sh
#
# Parallelises the BDT application step via HTCondor — one job per
# individual ROOT file, so all files run truly in parallel.
#
# Workflow:
#   1. Enumerate all individual UUID ROOT files across all samples
#   2. Write one condor job per file (input → per-sample tmp dir)
#   3. Submit to HTCondor and wait
#   4. hadd per-sample tmp outputs → single merged BDT file
#
# KINDISC_MODEL (000_common.sh) selects the model: xgboost (default) or nn
# (ONNX per-jet NN, scripts/nn_onnx/apply_kin_nn.py). Both write 'kindisc' in
# the same format; the NN goes to its own scored-array and condor directories.
# ─────────────────────────────────────────────────────────────────────────

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
USER_ID="${USER:?USER is not set}"
USER_HOME="/afs/desy.de/user/${USER_ID:0:1}/${USER_ID}"

CAMPAIGN=${CAMPAIGN:-Summer24}
YEAR=${YEAR:-2024}
CAMPAIGN_MC=${CAMPAIGN_MC:-Summer24}
YEAR_MC=${YEAR_MC:-2024}

source "${SCRIPT_DIR}/000_common.sh"

if [[ "$CAMPAIGN_MC" == *"-UL" ]]; then
  TT_SAMPLE="TTTo2L2Nu_TuneCP5_13TeV-powheg-pythia8"
else
  TT_SAMPLE="TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8"
fi

BASEDIR_ARRAYS_DATA="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_data_${CAMPAIGN_MC}_${YEAR}_sf_ttdilep_kin"
BASEDIR_ARRAYS_MC="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_MC_${CAMPAIGN_MC}_${YEAR}_sf_ttdilep_kin"
BASEDIR_ARRAYS_SYST="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_syst_MC_${CAMPAIGN_MC}_${YEAR}_sf_ttdilep_kin"
BASEDIR_ARRAYS_MINOR="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_minor_MC_${CAMPAIGN_MC}_${YEAR}_sf_ttdilep_kin"
# APPLY_SCRIPT, APPLY_ARGS, MODEL_BASE and BASEDIR_FIT depend on KINDISC_MODEL
source "${SCRIPT_DIR}/scripts/nn_onnx/select_kindisc_model.sh"
# Per-file tmp outputs are reused when they exist, so every model and pT
# variant needs its own condor dir: otherwise a run would merge files scored by
# another model (or, for LOWPT, from the nominal arrays). Both tags are empty for
# the nominal XGBoost chain, whose path is unchanged.
CONDOR_DIR="${BASEDIR}/condor_bdt/${CAMPAIGN_MC}_${YEAR_MC}${KINDISC_TAG}${LOWPT_TAG}"
CONDA_ACTIVATE="${CONDA_ACTIVATE:-${USER_HOME}/miniforge3/bin/activate}"
CONDA_ENV="${CONDA_ENV:-btv_coffea}" # set the enviroment path and name
FILES_PER_JOB=${FILES_PER_JOB:-10}   # ROOT files processed per condor job
CONDOR_BATCH_JOBS=${CONDOR_BATCH_JOBS:-500}  # condor jobs per submit batch

mkdir -p "$BASEDIR_FIT" "$CONDOR_DIR"/{configs,logs}

# ── Data periods ──────────────────────────────────────────────────────────
if [[ "$CAMPAIGN" == "Summer22" ]]; then
  PERIODS=("MuonEGRun2022C" "MuonEGRun2022D")
elif [[ "$CAMPAIGN" == "Summer22EE" ]]; then
  PERIODS=("MuonEGRun2022E" "MuonEGRun2022F" "MuonEGRun2022G")
elif [[ "$CAMPAIGN" == "Summer23" ]]; then
  PERIODS=("MuonEGRun2023C")
elif [[ "$CAMPAIGN" == "Summer23BPix" ]]; then
  PERIODS=("MuonEGRun2023D")
elif [[ "$CAMPAIGN" == "Summer24" ]]; then
  PERIODS=("MuonEGRun2024C" "MuonEGRun2024D" "MuonEGRun2024E" "MuonEGRun2024F" "MuonEGRun2024G" "MuonEGRun2024H" "MuonEGRun2024I")
elif [[ "$CAMPAIGN" == "Prompt25" ]]; then
  PERIODS=("MuonEGRun2025C" "MuonEGRun2025D" "MuonEGRun2025E" "MuonEGRun2025F" "MuonEGRun2025G")
elif [[ "$CAMPAIGN" == "2016preVFP-UL" ]]; then
  PERIODS=("MuonEGRun2016B" "MuonEGRun2016C" "MuonEGRun2016D" "MuonEGRun2016E" "MuonEGRun2016F")
elif [[ "$CAMPAIGN" == "2016postVFP-UL" ]]; then
  PERIODS=("MuonEGRun2016F" "MuonEGRun2016G" "MuonEGRun2016H")
elif [[ "$CAMPAIGN" == "2017-UL" ]]; then
  PERIODS=("MuonEGRun2017B" "MuonEGRun2017C" "MuonEGRun2017D" "MuonEGRun2017E" "MuonEGRun2017F")
elif [[ "$CAMPAIGN" == "2018-UL" ]]; then
  PERIODS=("MuonEGRun2018A" "MuonEGRun2018B" "MuonEGRun2018C" "MuonEGRun2018D")
else
  echo "ERROR: Unknown campaign ${CAMPAIGN}"; exit 1
fi

# ── MC systematics ────────────────────────────────────────────────────────
SYSTEMATICS=("JERTotalDown" "JERTotalUp")
for _JES_PREFIX in "JESTotal" "JES"; do
  for _DIR in "${_JES_PREFIX}Down" "${_JES_PREFIX}Up"; do
    [[ -d "${BASEDIR_ARRAYS_MC}/${_DIR}/${TT_SAMPLE}" ]] && SYSTEMATICS+=("${_DIR}")
  done
done

# Regrouped JES sources
SYSTEMATICS_REGROUPED=(
  "JESRegrouped_AbsoluteDown"             "JESRegrouped_AbsoluteUp"
  "JESRegrouped_Absolute_${YEAR_MC}Down"  "JESRegrouped_Absolute_${YEAR_MC}Up"
  "JESRegrouped_BBEC1Down"                "JESRegrouped_BBEC1Up"
  "JESRegrouped_BBEC1_${YEAR_MC}Down"     "JESRegrouped_BBEC1_${YEAR_MC}Up"
  "JESRegrouped_EC2Down"                  "JESRegrouped_EC2Up"
  "JESRegrouped_EC2_${YEAR_MC}Down"       "JESRegrouped_EC2_${YEAR_MC}Up"
  "JESRegrouped_FlavorQCDDown"            "JESRegrouped_FlavorQCDUp"
  "JESRegrouped_HFDown"                   "JESRegrouped_HFUp"
  "JESRegrouped_HF_${YEAR_MC}Down"        "JESRegrouped_HF_${YEAR_MC}Up"
  "JESRegrouped_RelativeBalDown"          "JESRegrouped_RelativeBalUp"
  "JESRegrouped_RelativeSample_${YEAR_MC}Down" "JESRegrouped_RelativeSample_${YEAR_MC}Up"
)

for SYS in "${SYSTEMATICS_REGROUPED[@]}"; do
  if [[ -d "${BASEDIR_ARRAYS_MC}/${SYS}/${TT_SAMPLE}" ]]; then
    SYSTEMATICS+=("$SYS")
  else
    echo "Skipping ${SYS}: directory not found in ${BASEDIR_ARRAYS_MC}/"
  fi
done

for SYS in "UESDown" "UESUp"; do
  [[ -d "${BASEDIR_ARRAYS_MC}/${SYS}/${TT_SAMPLE}" ]] && SYSTEMATICS+=("$SYS")
done

# Lepton energy scale / resolution. Produced by step 03 alongside the JES and JER
# variations; each is added only if its array directory exists, so a campaign
# without them degrades gracefully instead of failing.
for SYS in "ElectronScaleUp" "ElectronScaleDown" "ElectronSmearUp" "ElectronSmearDown" \
           "MuonScaleUp" "MuonScaleDown" "MuonResolUp" "MuonResolDown"; do
  if [[ -d "${BASEDIR_ARRAYS_MC}/${SYS}/${TT_SAMPLE}" ]]; then
    SYSTEMATICS+=("$SYS")
  else
    echo "Skipping ${SYS}: directory not found in ${BASEDIR_ARRAYS_MC}/"
  fi
done

SYSTEMATICS_ALT=(
  "TTto2L2Nu_TuneCP5Up_13p6TeV_powheg-pythia8"
  "TTto2L2Nu_TuneCP5Down_13p6TeV_powheg-pythia8"
  "TTto2L2Nu_MT-175p5_TuneCP5_13p6TeV_powheg-pythia8"
  "TTto2L2Nu_MT-171p5_TuneCP5_13p6TeV_powheg-pythia8"
  "TTto2L2Nu_Hdamp-418_TuneCP5_13p6TeV_powheg-pythia8"
  "TTto2L2Nu_Hdamp-158_TuneCP5_13p6TeV_powheg-pythia8"
  "TTto2L2Nu_Par-Hdamp-158_TuneCP5_13p6TeV_powheg-pythia8"
  "TTto2L2Nu_Par-Hdamp-418_TuneCP5_13p6TeV_powheg-pythia8"
  "TTto2L2Nu_Par-MT-171p5_TuneCP5_13p6TeV_powheg-pythia8"
  "TTto2L2Nu_Par-MT-175p5_TuneCP5_13p6TeV_powheg-pythia8"
)

# ── Step 1: enumerate per-file jobs ──────────────────────────────────────
echo ""
echo "══════════════════════════════════════════════════════════════"
echo " Step 1 – Enumerate per-file jobs"
echo "══════════════════════════════════════════════════════════════"

QUEUE_FILE="$CONDOR_DIR/configs/queue.txt"
MERGE_MANIFEST="$CONDOR_DIR/configs/merge_manifest.json"
> "$QUEUE_FILE"

# Build PERIODS_STR and SYSTEMATICS_STR for python
PERIODS_STR="${PERIODS[*]}"
SYSTEMATICS_STR="${SYSTEMATICS[*]}"
SYSTEMATICS_ALT_STR=$(printf '%s\n' "${SYSTEMATICS_ALT[@]}")

python3 - \
  "$CONDOR_DIR" "$BASEDIR_FIT" "$BASEDIR_ARRAYS_DATA" "$BASEDIR_ARRAYS_MC" \
  "$BASEDIR_ARRAYS_SYST" "$BASEDIR_ARRAYS_MINOR" "$TT_SAMPLE" "$QUEUE_FILE" "$MERGE_MANIFEST" \
  "$PERIODS_STR" "$SYSTEMATICS_STR" "$SYSTEMATICS_ALT_STR" \
  <<'PYEOF'
import os, re, json, sys, glob

UUID_RE = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}_\d+\.root$')

(condor_dir, basedir_fit, arrays_data, arrays_mc, arrays_syst, arrays_minor,
 tt_sample, queue_file, manifest_f,
 periods_str, systematics_str, systematics_alt_str) = sys.argv[1:13]

periods        = periods_str.split()
systematics    = systematics_str.split()
alt_samples    = [l.strip() for l in systematics_alt_str.splitlines() if l.strip()]
config_dir     = os.path.join(condor_dir, "configs")
FILES_PER_JOB  = int(os.environ.get('FILES_PER_JOB', '10'))

# Build (label, input_dir, final_output) list
samples = []
for p in periods:
    samples.append((p + "_BDT",
                    os.path.join(arrays_data, "nominal", p),
                    os.path.join(basedir_fit, p + "_BDT.root")))

samples.append((tt_sample + "_None_BDT",
                os.path.join(arrays_mc, "nominal", tt_sample),
                os.path.join(basedir_fit, tt_sample + "_None_BDT.root")))

for sys in systematics:
    lbl = tt_sample + "_" + sys + "_BDT"
    samples.append((lbl,
                    os.path.join(arrays_mc, sys, tt_sample),
                    os.path.join(basedir_fit, lbl + ".root")))

for alt in alt_samples:
    lbl = alt + "_BDT"
    samples.append((lbl,
                    os.path.join(arrays_syst, "nominal", alt),
                    os.path.join(basedir_fit, lbl + ".root")))

# minor (non-ttbar) MC backgrounds — auto-detected sample subdirs
minor_nominal = os.path.join(arrays_minor, "nominal")
if os.path.isdir(minor_nominal):
    for sample in sorted(os.listdir(minor_nominal)):
        sdir = os.path.join(minor_nominal, sample)
        if not os.path.isdir(sdir):
            continue
        lbl = sample + "_BDT"
        samples.append((lbl, sdir, os.path.join(basedir_fit, lbl + ".root")))

# Clear stale per-job configs before regenerating. job_id restarts at 0 on every
# run, so a resubmission rewrites job_00000..job_000NN with NEW content while the
# configs from the previous, larger run linger. Those leftovers are what the
# stale batch files used to point at, and keeping them around means the configs
# on disk no longer describe any single coherent submission. Everything here is
# regenerated from the current queue, so removing them first is safe.
_stale_cfgs = glob.glob(os.path.join(config_dir, "job_*.txt"))
for _c in _stale_cfgs:
    os.remove(_c)
if _stale_cfgs:
    print(f"  Cleared {len(_stale_cfgs)} stale job configs from a previous run")

job_id = 0
merge_info = {}
queue_lines = []

for label, indir, final_output in samples:
    if os.path.isfile(final_output):
        print(f"  [SKIP] {label}")
        continue
    if not os.path.isdir(indir):
        print(f"  [MISS] {label} — {indir}")
        continue

    uuid_files = sorted([
        os.path.join(indir, f) for f in os.listdir(indir)
        if f.endswith('.root') and UUID_RE.match(f)
    ])
    if not uuid_files:
        print(f"  [WARN] {label} — no UUID files in {indir}")
        continue

    tmp_dir = os.path.join(condor_dir, "tmp", label)
    os.makedirs(tmp_dir, exist_ok=True)

    per_file_outputs = []
    for fpath in uuid_files:
        stem = os.path.splitext(os.path.basename(fpath))[0]
        per_file_outputs.append(os.path.join(tmp_dir, stem + "_BDT.root"))

    # Group into chunks; skip chunk only if ALL outputs already exist
    new_jobs = 0
    for i in range(0, len(uuid_files), FILES_PER_JOB):
        chunk_in  = uuid_files[i:i+FILES_PER_JOB]
        chunk_out = per_file_outputs[i:i+FILES_PER_JOB]
        if all(os.path.isfile(o) for o in chunk_out):
            continue
        cfg = os.path.join(config_dir, f"job_{job_id:05d}.txt")
        with open(cfg, "w") as fh:
            for inp, out in zip(chunk_in, chunk_out):
                fh.write(inp + "\n" + out + "\n")
        queue_lines.append(os.path.abspath(cfg))
        job_id += 1
        new_jobs += 1

    merge_info[label] = {"final_output": final_output,
                         "tmp_dir": tmp_dir,
                         "per_file_outputs": per_file_outputs}
    print(f"  {label}: {len(uuid_files)} files, {new_jobs} new jobs")

with open(queue_file, "w") as fh:
    fh.write("\n".join(queue_lines) + ("\n" if queue_lines else ""))
with open(manifest_f, "w") as fh:
    json.dump(merge_info, fh, indent=2)

print(f"\n  Total new jobs: {len(queue_lines)}")
PYEOF

NJOBS=$(wc -l < "$QUEUE_FILE")
echo "  Jobs in queue: $NJOBS"

if [[ "$NJOBS" -gt 0 ]]; then
  BATCH_DIR="$CONDOR_DIR/batches"
  mkdir -p "$BATCH_DIR"

  # Clear stale batch and submit files from previous submissions BEFORE
  # regenerating. Both are derived entirely from the current QUEUE_FILE, so
  # anything left over describes work from an earlier run.
  #
  # This matters: the generator below writes only as many queue_NNN.txt files as
  # the current job count needs, but the glob further down picks up everything
  # matching queue_*.txt. Without this cleanup, a resubmission of (say) 31
  # remaining jobs writes one new queue_000.txt and then ALSO submits the
  # leftover queue_001..NNN from the previous full run — thousands of jobs that
  # re-score already-finished files, wasting CPU and re-filling the disk.
  rm -f "$BATCH_DIR"/queue_*.txt 2>/dev/null || true
  rm -f "$CONDOR_DIR"/queue_*.sub 2>/dev/null || true

  python3 - "$QUEUE_FILE" "$BATCH_DIR" "$CONDOR_BATCH_JOBS" <<'PYEOF'
import os
import sys

queue_file, batch_dir, batch_size = sys.argv[1], sys.argv[2], int(sys.argv[3])
with open(queue_file) as fh:
    queue_paths = [line.strip() for line in fh if line.strip()]

if not queue_paths:
    sys.exit(0)

for batch_index in range(0, len(queue_paths), batch_size):
    batch_id = batch_index // batch_size
    batch_path = os.path.join(batch_dir, f"queue_{batch_id:03d}.txt")
    with open(batch_path, "w") as fh:
        fh.write("\n".join(queue_paths[batch_index:batch_index + batch_size]) + "\n")
PYEOF

  mapfile -t BATCH_FILES < <(printf '%s\n' "$BATCH_DIR"/queue_*.txt)
  if [[ ! -e "${BATCH_FILES[0]}" ]]; then
    BATCH_FILES=()
  fi

# ── Step 2: wrapper + submit file ────────────────────────────────────────
echo ""
echo "══════════════════════════════════════════════════════════════"
echo " Step 2 – Write HTCondor submit files"
echo "══════════════════════════════════════════════════════════════"

cat > "$CONDOR_DIR/wrapper_bdt.sh" <<WEOF
#!/bin/bash
USER_ID="\${USER:?USER is not set}"
export HOME="/afs/desy.de/user/\${USER_ID:0:1}/\${USER_ID}"
# Pin BLAS/OpenMP/XGBoost to the single requested slot CPU.  Without this,
# XGBoost sees the full core count of the execute node (e.g. 48 on batch10xx)
# and its per-thread buffers can blow the 4 GB request -> HOLD code 26.
export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1
export XGBOOST_NTHREAD=1
CONFIG="\$1"
shift
source "${CONDA_ACTIVATE}"
conda activate "${CONDA_ENV}"

EXIT_CODE=0
while IFS= read -r INPUT && IFS= read -r OUTPUT; do
  echo "[\$(date)] \$(hostname): \$(basename "\$INPUT")"
  python3 "${APPLY_SCRIPT}" "\$INPUT" "\$OUTPUT" ${APPLY_ARGS} || EXIT_CODE=\$?
done < "\$CONFIG"
echo "[\$(date)] exit \$EXIT_CODE"
exit \$EXIT_CODE
WEOF
chmod +x "$CONDOR_DIR/wrapper_bdt.sh"

cat > "$CONDOR_DIR/submit.sub" <<SEOF
universe       = vanilla
executable     = ${CONDOR_DIR}/wrapper_bdt.sh
arguments      = \$(config_path)

output         = ${CONDOR_DIR}/logs/\$(Cluster).\$(Process).out
error          = ${CONDOR_DIR}/logs/\$(Cluster).\$(Process).err
log            = ${CONDOR_DIR}/logs/condor.log

+RequestRuntime = 1800
RequestMemory   = 4000
RequestCpus     = 1

queue config_path from ${QUEUE_FILE}
SEOF

echo "  Submit: $CONDOR_DIR/submit.sub  ($NJOBS jobs total, ${CONDOR_BATCH_JOBS} per batch)"

# ── Step 3: submit ────────────────────────────────────────────────────────
echo ""
echo "══════════════════════════════════════════════════════════════"
echo " Step 3 – Submit to HTCondor"
echo "══════════════════════════════════════════════════════════════"
rm -f "$CONDOR_DIR"/logs/*.out "$CONDOR_DIR"/logs/*.err "$CONDOR_DIR"/logs/condor.log "$CONDOR_DIR"/logs/queue_*.log 2>/dev/null || true

if (( ${#BATCH_FILES[@]} == 0 )); then
  echo "  No batch queue files created; skipping submission."
else
  for batch_queue in "${BATCH_FILES[@]}"; do
    batch_name="$(basename "${batch_queue%.txt}")"
    batch_submit="$CONDOR_DIR/${batch_name}.sub"
    batch_log="$CONDOR_DIR/logs/${batch_name}.log"
    batch_jobs=$(wc -l < "$batch_queue")

    rm -f "$CONDOR_DIR"/logs/${batch_name}.* "$batch_log" 2>/dev/null || true
    : > "$batch_log"

    cat > "$batch_submit" <<SEOF
universe       = vanilla
executable     = ${CONDOR_DIR}/wrapper_bdt.sh
arguments      = \$(config_path)

output         = ${CONDOR_DIR}/logs/${batch_name}.\$(Cluster).\$(Process).out
error          = ${CONDOR_DIR}/logs/${batch_name}.\$(Cluster).\$(Process).err
log            = ${batch_log}

+RequestRuntime = 1800
RequestMemory   = 4000
RequestCpus     = 1

queue config_path from ${batch_queue}
SEOF

    echo "  [BATCH] ${batch_name}: ${batch_jobs} jobs"

    SUBMIT_OUTPUT=$(condor_submit "$batch_submit")
    echo "$SUBMIT_OUTPUT"
    CLUSTER_ID=$(echo "$SUBMIT_OUTPUT" | grep -oP 'cluster \K[0-9]+' || true)
    if [[ -n "$CLUSTER_ID" ]]; then
      echo "  Cluster $CLUSTER_ID — waiting for ${batch_jobs} jobs …"
    else
      echo "  Waiting for ${batch_jobs} jobs …"
    fi

    condor_wait "$batch_log"
  done
fi

# ── Step 4: wait ──────────────────────────────────────────────────────────
echo ""
echo "══════════════════════════════════════════════════════════════"
echo " Step 4 – Wait for jobs"
echo "══════════════════════════════════════════════════════════════"
echo "  All jobs finished."

NFAIL=0
for errfile in "$CONDOR_DIR"/logs/*.err; do
  if [[ -s "$errfile" ]] && grep -q "Traceback\|Error:" "$errfile" 2>/dev/null; then
    echo "  ⚠ $errfile:"; tail -2 "$errfile" | sed 's/^/      /'
    (( NFAIL++ )) || true
  fi
done
[[ $NFAIL -gt 0 ]] && echo "  ⚠ WARNING: $NFAIL job(s) had errors"

fi  # end NJOBS > 0

# ── Step 5: hadd per-sample outputs ──────────────────────────────────────
echo ""
echo "══════════════════════════════════════════════════════════════"
echo " Step 5 – Merge per-file outputs with hadd"
echo "══════════════════════════════════════════════════════════════"

unset PYTHONHOME PYTHONPATH
# Disable -u temporarily: LCG setup.sh references unbound $COMPILER
set +u
source /cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/setup.sh
set -u

python3 - "$MERGE_MANIFEST" <<'PYEOF'
import json, os, subprocess, sys

with open(sys.argv[1]) as fh:
    merge_info = json.load(fh)

# Minimum plausible size of a per-file BDT output. Real outputs are ~2-4 MB.
# Three distinct corruption modes were observed after a disk-full incident:
#   1. 0-byte files          — job died mid-write
#   2. ~1.8 kB files         — valid ROOT container but NO keys at all
#   3. full-size, all-zero   — allocated but content never reached disk
# Modes 1-2 are caught by size (smallest good file ~53 kB vs largest bad
# ~1.8 kB); mode 3 needs the magic-byte check in is_valid_root() below.
# Left unchecked, all three make hadd either abort — killing the merge for the
# whole sample — or silently drop events from the merged output.
MIN_TMP_BYTES = 10_000


def is_valid_root(path):
    """Cheap integrity check for a per-file BDT output.

    Size alone is not enough: a job killed after the file was allocated but
    before the content reached disk leaves a FULL-SIZE file (~2.8 MB) whose
    bytes are all zero. hadd aborts on it with 'exiting due to error', which
    previously killed the whole merge. Every real ROOT file starts with the
    ASCII magic 'root', so checking the first four bytes catches this for
    essentially no cost (no ROOT/uproot import, one 4-byte read).
    """
    try:
        if os.path.getsize(path) < MIN_TMP_BYTES:
            return False
        with open(path, "rb") as fh:
            return fh.read(4) == b"root"
    except OSError:
        return False


failed = []

for label, info in merge_info.items():
    final = info["final_output"]
    if os.path.isfile(final):
        print(f"  [SKIP] {label}")
        continue

    present = [f for f in info["per_file_outputs"] if os.path.isfile(f)]

    # Reject truncated/empty inputs BEFORE merging. Without this, hadd either
    # aborts (leaving a ~1 kB stub that later looks like a finished output and
    # gets skipped) or silently produces a short file — a JES variation was
    # observed 2.4% low in events with no error reported anywhere.
    good = [f for f in present if is_valid_root(f)]
    damaged = len(present) - len(good)
    missing = len(info["per_file_outputs"]) - len(present)

    if damaged or missing:
        print(f"  [INCOMPLETE] {label} — {missing} missing, {damaged} damaged "
              f"of {len(info['per_file_outputs'])} expected")
        print(f"               refusing to merge; delete the damaged files and "
              f"re-run this step to regenerate them.")
        failed.append(label)
        continue

    if not good:
        print(f"  [WARN] {label} — no outputs to merge")
        failed.append(label)
        continue

    print(f"  hadd {label} ({len(good)} files) → {os.path.basename(final)}")
    ret = subprocess.run(["hadd", "-f", final] + good, capture_output=True, text=True)
    if ret.returncode != 0:
        print(f"    ERROR: {ret.stderr[-300:]}")
        # Never leave a partial merge behind: it would be mistaken for a
        # finished output by the [SKIP] check above on the next run.
        if os.path.isfile(final):
            os.remove(final)
            print(f"    removed partial output {os.path.basename(final)}")
        failed.append(label)
    else:
        print(f"    ✓  {final}")

if failed:
    print(f"\n  {len(failed)} sample(s) NOT merged: {', '.join(sorted(failed)[:8])}"
          + (" ..." if len(failed) > 8 else ""))
    print("  Re-run this step to regenerate the missing per-file outputs.")
PYEOF

# ── Step 6: validate merged outputs against the nominal sample ───────────
# A merge can succeed and still be short if some inputs were silently empty.
# Compare each ttbar variation's event count against the nominal one: they run
# over identical input files, so they should agree to well under a percent.
echo ""
echo "══════════════════════════════════════════════════════════════"
echo " Step 6 – Validate merged event counts"
echo "══════════════════════════════════════════════════════════════"

python3 - "$BASEDIR_FIT" "$TT_SAMPLE" <<'PYEOF'
import glob, os, sys

basedir_fit, tt_sample = sys.argv[1], sys.argv[2]
try:
    import uproot
except ImportError:
    print("  (uproot unavailable — skipping event-count validation)")
    sys.exit(0)

ref_path = os.path.join(basedir_fit, f"{tt_sample}_None_BDT.root")
if not os.path.isfile(ref_path):
    print("  (nominal MC not merged yet — skipping validation)")
    sys.exit(0)

def entries(path):
    """Event count of a merged file, or None if it is unusable.

    num_entries alone is NOT sufficient: a broken hadd can leave a file whose
    tree header reports a plausible count while the per-branch basket offsets
    disagree with it. Such a file opens fine, passes an event-count comparison,
    and only fails much later — the observed case produced JER templates full
    of 1e307 values and NaN, which killed text2workspace with "Bogus norm nan".
    Touching entry_offsets on every branch forces that inconsistency to surface
    here, where it is cheap to fix, instead of three steps downstream.
    """
    try:
        with uproot.open(path) as fh:
            if "Events" not in [k.split(";")[0] for k in fh.keys()]:
                return None
            tree = fh["Events"]
            for branch in tree.keys():
                tree[branch].entry_offsets
            return tree.num_entries
    except Exception:
        return None

ref = entries(ref_path)
if not ref:
    print("  (nominal MC unreadable — skipping validation)")
    sys.exit(0)

print(f"  reference (nominal MC): {ref:,} events")
bad = []
for path in sorted(glob.glob(os.path.join(basedir_fit, f"{tt_sample}_*_BDT.root"))):
    if path == ref_path:
        continue
    n = entries(path)
    name = os.path.basename(path)
    if n is None:
        print(f"    UNREADABLE  {name}")
        bad.append(name)
        continue
    dev = 100.0 * (n - ref) / ref
    # Genuine JES/JER variations shift the selection, so a real spread is
    # expected: AbsoluteDown and RelativeSample_2024Up legitimately sit at
    # -1.3% because their SOURCE arrays contain that many fewer events. A 1%
    # cut flags those as broken; 5% still catches a whole lost chunk (~0.04%
    # each, but real losses came in the hundreds) without crying wolf.
    if dev < -5.0:
        print(f"    SHORT {dev:+6.2f}%  {n:>12,}  {name}")
        bad.append(name)

if bad:
    print(f"\n  WARNING: {len(bad)} merged file(s) look incomplete.")
    print("  Delete them and re-run this step; do NOT use them for templates.")
else:
    print("  All merged ttbar variations consistent with the nominal sample.")
PYEOF

echo ""
echo "══════════════════════════════════════════════════════════════"
echo " ✓ BDT application complete"
echo "══════════════════════════════════════════════════════════════"
echo "  Output: ${BASEDIR_FIT}/"
echo "  Files : $(ls -1 "${BASEDIR_FIT}"/*.root 2>/dev/null | wc -l) ROOT files"

# ── Step 7: BDT-score the same-sign control region (low-pT only) ─────────
# The fake-lepton templates need kindisc on the same-sign arrays, so score them
# here with the SAME models used for the measurement region. Directory mode
# loads the models once per sample instead of once per file. Skipped silently
# when the same-sign arrays do not exist (i.e. step 03 ran without LOWPT).
SS_BASE="${BASEDIR}/arrays_lowpt_samesign"
if [[ "${LOWPT}" == "true" && -d "$SS_BASE" ]]; then
  echo ""
  echo "══════════════════════════════════════════════════════════════"
  echo " Step 7 – BDT for the same-sign control region"
  echo "══════════════════════════════════════════════════════════════"
  SS_OUT_DATA="${BASEDIR}/ss_bdt${KINDISC_TAG}/data"
  SS_OUT_MC="${BASEDIR}/ss_bdt${KINDISC_TAG}/mc"
  mkdir -p "$SS_OUT_DATA" "$SS_OUT_MC"
  set +u; source "${CONDA_ACTIVATE}"; conda activate "${CONDA_ENV}"; set -u
  export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 XGBOOST_NTHREAD=1
  for sdir in "$SS_BASE"/*/nominal/*/; do
    [[ -d "$sdir" ]] || continue
    sample=$(basename "$sdir")
    parent=$(basename "$(dirname "$(dirname "$sdir")")")
    # Route on the JSON the tree came from, not on a suffix. The runner names the
    # array tree after --output, so the data tree is "arrays_hists_ss_data" (or
    # "arrays_hists_ss" for older hand-made runs) while MC trees end in _MC.
    # A suffix test like *_ss silently misfiles "arrays_hists_ss_data" as MC,
    # which would subtract the same-sign data from itself.
    case "$parent" in
      *_minor_MC|*_MC) dest="$SS_OUT_MC" ;;
      *_ss_data|*_ss)  dest="$SS_OUT_DATA" ;;
      *) echo "    [WARN] cannot classify tree '$parent'; skipping"; continue ;;
    esac
    out="${dest}/${sample}_BDT.root"
    if [[ -f "$out" ]]; then echo "  [SKIP] ${sample}"; continue; fi
    echo "  scoring ${sample}"
    # Write to a temporary name and move into place only on success. A killed or
    # failed job otherwise leaves a TRUNCATED output that looks complete: the
    # next run skips it, and the short event count silently propagates into the
    # prompt subtraction of the fake estimate.
    tmp="${out}.partial"
    rm -f "$tmp"
    if python3 "${APPLY_SCRIPT}" "$sdir" "$tmp" ${APPLY_ARGS} >/dev/null 2>&1; then
      mv -f "$tmp" "$out"
      echo "    -> $(basename "$out")"
    else
      rm -f "$tmp"
      echo "    [WARN] failed: ${sample}"
    fi
  done
  echo "  same-sign BDT outputs: data=$(ls -1 "$SS_OUT_DATA"/*.root 2>/dev/null | wc -l) mc=$(ls -1 "$SS_OUT_MC"/*.root 2>/dev/null | wc -l)"
fi
