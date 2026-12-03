#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────
# 05a_submit_kindisc_condor.sh
#
# HTCondor back-end of step 05. Not run by hand: it is called by
#   05_apply_bdt_xgboost.sh   (XGBoost BDT)
#   05_apply_nn_onnx.sh       (per-jet NN, ONNX)
# with USE_HTCONDOR=true. It does not know which model it runs; the caller
# passes everything model-specific through these environment variables:
#
#   APPLY_SCRIPT  python script called as  APPLY_SCRIPT INPUT OUTPUT APPLY_ARGS
#   APPLY_ARGS    model arguments of that script
#   MODEL_LABEL   short name for the log output ("xgboost", "nn")
#   BASEDIR_FIT   where the merged <sample>_BDT.root files are written
#   CONDOR_DIR    job configs, logs and per-file outputs. Per-file outputs are
#                 reused when they exist, so every model needs its own dir.
#
# Workflow:
#   1. List the per-chunk ROOT files of every sample, one job per FILES_PER_JOB
#   2. Write the job wrapper
#   3. Submit to HTCondor (in batches of CONDOR_BATCH_JOBS) and wait
#   4. hadd the per-file outputs of each sample into <sample>_BDT.root
#   5. Check the merged event counts against the nominal ttbar sample
# Re-running the script only redoes what is missing.
# Background on the checks: .claude/notes/robustness_checks.md
# ─────────────────────────────────────────────────────────────────────────

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
USER_ID="${USER:?USER is not set}"
USER_HOME="/afs/desy.de/user/${USER_ID:0:1}/${USER_ID}"

CAMPAIGN=Summer24
YEAR=2024

source "${SCRIPT_DIR}/000_common.sh"

TT_SAMPLE="TTto2L2Nu_TuneCP5_13p6TeV_powheg-pythia8"

BASEDIR_ARRAYS_DATA="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_data_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin"
BASEDIR_ARRAYS_MC="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin"
BASEDIR_ARRAYS_SYST="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_syst_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin"
BASEDIR_ARRAYS_MINOR="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_minor_MC_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin"

# Model-specific settings, provided by the calling 05_apply_*.sh script
for _var in APPLY_SCRIPT APPLY_ARGS MODEL_LABEL BASEDIR_FIT CONDOR_DIR; do
  if [[ -z "${!_var:-}" ]]; then
    echo "ERROR: ${_var} is not set. Run 05_apply_bdt_xgboost.sh or 05_apply_nn_onnx.sh instead." >&2
    exit 1
  fi
done
echo ">>> model:         ${MODEL_LABEL}  (${APPLY_SCRIPT##*/} ${APPLY_ARGS})"
echo ">>> scored arrays: ${BASEDIR_FIT}"
echo ">>> condor dir:    ${CONDOR_DIR}"
# conda used inside the jobs: MINIFORGE if set, else ~/miniforge3, else the one on dust
if [[ -z "${MINIFORGE:-}" ]]; then
  if [[ -d "${USER_HOME}/miniforge3" ]]; then
    MINIFORGE="${USER_HOME}/miniforge3"
  else
    MINIFORGE="/data/dust/user/${USER_ID}/miniforge3"
  fi
fi
CONDA_ACTIVATE="${CONDA_ACTIVATE:-${MINIFORGE}/bin/activate}"
CONDA_ENV="${CONDA_ENV:-btv_coffea}"
FILES_PER_JOB=${FILES_PER_JOB:-10}   # ROOT files processed per condor job
CONDOR_BATCH_JOBS=${CONDOR_BATCH_JOBS:-500}  # condor jobs per submit batch

mkdir -p "$BASEDIR_FIT" "$CONDOR_DIR"/{configs,logs}

# ── Data periods ──────────────────────────────────────────────────────────
PERIODS=("MuonEGRun2024C" "MuonEGRun2024D" "MuonEGRun2024E" "MuonEGRun2024F" "MuonEGRun2024G" "MuonEGRun2024H" "MuonEGRun2024I")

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
  "JESRegrouped_Absolute_${YEAR}Down"  "JESRegrouped_Absolute_${YEAR}Up"
  "JESRegrouped_BBEC1Down"                "JESRegrouped_BBEC1Up"
  "JESRegrouped_BBEC1_${YEAR}Down"     "JESRegrouped_BBEC1_${YEAR}Up"
  "JESRegrouped_EC2Down"                  "JESRegrouped_EC2Up"
  "JESRegrouped_EC2_${YEAR}Down"       "JESRegrouped_EC2_${YEAR}Up"
  "JESRegrouped_FlavorQCDDown"            "JESRegrouped_FlavorQCDUp"
  "JESRegrouped_HFDown"                   "JESRegrouped_HFUp"
  "JESRegrouped_HF_${YEAR}Down"        "JESRegrouped_HF_${YEAR}Up"
  "JESRegrouped_RelativeBalDown"          "JESRegrouped_RelativeBalUp"
  "JESRegrouped_RelativeSample_${YEAR}Down" "JESRegrouped_RelativeSample_${YEAR}Up"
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

# Lepton energy scale / resolution (only if present)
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

# ── Step 1: per-file jobs ────────────────────────────────────────────────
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

# Remove the job configs of a previous run (they are regenerated below)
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

  # Remove batch/submit files of a previous run, otherwise the glob below
  # would submit them again.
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

# ── Step 2: job wrapper ──────────────────────────────────────────────────
echo ""
echo "══════════════════════════════════════════════════════════════"
echo " Step 2 – Write the HTCondor job wrapper"
echo "══════════════════════════════════════════════════════════════"

cat > "$CONDOR_DIR/wrapper_kindisc.sh" <<WEOF
#!/bin/bash
USER_ID="\${USER:?USER is not set}"
export HOME="/afs/desy.de/user/\${USER_ID:0:1}/\${USER_ID}"
# One thread only: otherwise XGBoost uses all cores of the node and exceeds 4 GB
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
chmod +x "$CONDOR_DIR/wrapper_kindisc.sh"
echo "  Wrapper: $CONDOR_DIR/wrapper_kindisc.sh  ($NJOBS jobs total, ${CONDOR_BATCH_JOBS} per batch)"

# ── Step 3: submit and wait ──────────────────────────────────────────────
echo ""
echo "══════════════════════════════════════════════════════════════"
echo " Step 3 – Submit to HTCondor and wait"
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
executable     = ${CONDOR_DIR}/wrapper_kindisc.sh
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

# ── Step 4: hadd per-sample outputs ──────────────────────────────────────
echo ""
echo "══════════════════════════════════════════════════════════════"
echo " Step 4 – Merge per-file outputs with hadd"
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

# Real per-file outputs are ~2-4 MB; damaged ones are tiny or all zeros.
MIN_TMP_BYTES = 10_000


def is_valid_root(path):
    """Cheap integrity check: minimum size and the ROOT magic bytes 'root'."""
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

    # Never merge a sample with missing or damaged inputs: the result would be short.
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
        # Remove a partial merge, otherwise the next run would [SKIP] it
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

# ── Step 5: validate merged outputs against the nominal sample ───────────
# Every ttbar variation runs over the same input files as the nominal sample,
# so their event counts must be close.
echo ""
echo "══════════════════════════════════════════════════════════════"
echo " Step 5 – Validate merged event counts"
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

    Reading entry_offsets of every branch also catches a broken hadd whose
    header reports a plausible num_entries.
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
    # JES/JER variations change the selection by up to ~1.5 %; -5 % means lost files.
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
echo " ✓ kindisc application (${MODEL_LABEL}) complete"
echo "══════════════════════════════════════════════════════════════"
echo "  Output: ${BASEDIR_FIT}/"
echo "  Files : $(ls -1 "${BASEDIR_FIT}"/*.root 2>/dev/null | wc -l) ROOT files"
