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

BASEDIR_ARRAYS_DATA="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_data_${CAMPAIGN}_${YEAR}_sf_ttdilep_kin"
BASEDIR_ARRAYS_MC="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_MC_${CAMPAIGN_MC}_${YEAR_MC}_sf_ttdilep_kin"
BASEDIR_ARRAYS_SYST="${BASEDIR_ARRAYS}/arrays_sf_ttdilep_kin_syst_MC_${CAMPAIGN_MC}_${YEAR_MC}_sf_ttdilep_kin"
MODEL_BASE="${BASEDIR_BDT}/${CAMPAIGN_MC}_xgboost"
BASEDIR_FIT="${BASEDIR_ARRAYS_BDT}/${CAMPAIGN}_${YEAR}_xgboost"
CONDOR_DIR="${BASEDIR}/condor_bdt/${CAMPAIGN}_${YEAR}"
APPLY_SCRIPT="${SCRIPT_DIR}/scripts/bdt_xgboost/apply_kin_bdt.py"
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
  "$BASEDIR_ARRAYS_SYST" "$TT_SAMPLE" "$QUEUE_FILE" "$MERGE_MANIFEST" \
  "$PERIODS_STR" "$SYSTEMATICS_STR" "$SYSTEMATICS_ALT_STR" \
  <<'PYEOF'
import os, re, json, sys

UUID_RE = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}_\d+\.root$')

(condor_dir, basedir_fit, arrays_data, arrays_mc, arrays_syst,
 tt_sample, queue_file, manifest_f,
 periods_str, systematics_str, systematics_alt_str) = sys.argv[1:12]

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
CONFIG="\$1"
shift
source "${CONDA_ACTIVATE}"
conda activate "${CONDA_ENV}"

EXIT_CODE=0
while IFS= read -r INPUT && IFS= read -r OUTPUT; do
  echo "[\$(date)] \$(hostname): \$(basename "\$INPUT")"
  python3 "${APPLY_SCRIPT}" "\$INPUT" "\$OUTPUT" --model_base "${MODEL_BASE}" --campaign "${CAMPAIGN_MC}" || EXIT_CODE=\$?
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

for label, info in merge_info.items():
    final = info["final_output"]
    if os.path.isfile(final):
        print(f"  [SKIP] {label}")
        continue
    outputs = [f for f in info["per_file_outputs"] if os.path.isfile(f)]
    if not outputs:
        print(f"  [WARN] {label} — no outputs to merge"); continue
    missing = len(info["per_file_outputs"]) - len(outputs)
    if missing:
        print(f"  [WARN] {label} — {missing} files missing (job failures?)")
    print(f"  hadd {label} ({len(outputs)} files) → {os.path.basename(final)}")
    ret = subprocess.run(["hadd", "-f", final] + outputs, capture_output=True, text=True)
    if ret.returncode != 0:
        print(f"    ERROR: {ret.stderr[-300:]}")
    else:
        print(f"    ✓  {final}")
PYEOF

echo ""
echo "══════════════════════════════════════════════════════════════"
echo " ✓ BDT application complete"
echo "══════════════════════════════════════════════════════════════"
echo "  Output: ${BASEDIR_FIT}/"
echo "  Files : $(ls -1 "${BASEDIR_FIT}"/*.root 2>/dev/null | wc -l) ROOT files"
