#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────
# 07a_submit_templates_condor.sh
#
# Parallelises the slow template-creation step via HTCondor at DESY bird.
# Replaces the single-machine multiprocessing.Pool in 07_run_fit.sh.
#
# Workflow:
#   1. Classify BDT ROOT files by key (data, mc, mcjesup, …)
#   2. Split large keys into ~2 M-event chunks
#   3. Write per-job JSON configs + condor submit file
#   4. Submit to HTCondor, wait for completion
#   5. Merge per-job ROOT files with hadd → final template file
#
# Usage:
#   bash 07a_submit_templates_condor.sh
# ─────────────────────────────────────────────────────────────────────────

# ── LCG environment ──────────────────────────────────────────────────────
unset PYTHONHOME PYTHONPATH
echo "Activating LCG_104 …"
set +u  # LCG setup.sh uses unbound variables
source /cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/setup.sh
set -u
PY=/cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/bin/python3

# ── campaign settings ─────────────────────────────────────────────────────
# When called from 07_run_fit.sh these are inherited via the environment.
# When running standalone, the defaults below are used.
# CAMPAIGN=Summer22; YEAR=2022; LUMI=7980;
# CAMPAIGN=Summer22EE; YEAR=2022; LUMI=26670;
# CAMPAIGN=Summer23; YEAR=2023; LUMI=17794;
# CAMPAIGN=Summer23BPix; YEAR=2023; LUMI=9451;
# CAMPAIGN=Summer24; YEAR=2024; LUMI=106188;
CAMPAIGN=${CAMPAIGN:-Prompt25}; YEAR=${YEAR:-2025}; LUMI=${LUMI:-110717};

# Set TAGGER_MODE=ctag to run the charm-tagger b-efficiency measurement.
# Default is btag (standard b-tagger scale factor derivation).
TAGGER_MODE=${TAGGER_MODE:-btag}

if [[ "$TAGGER_MODE" == "ctag" ]]; then
  TAGGER_KEY="btagUParTAK4CvL_CvB"
  TAGGER_JSON="metadata/charm_taggers_${CAMPAIGN}.json"
elif [[ "$CAMPAIGN" == *"-UL" ]]; then
  TAGGER_KEY="btagDeepFlavB"
  TAGGER_JSON="metadata/taggers_${CAMPAIGN}.json"
else
  TAGGER_KEY="btagUParTAK4B"
  TAGGER_JSON="metadata/taggers_${CAMPAIGN}.json"
fi

source 000_common.sh
# Inherit BASEDIR_FIT from 07_run_fit_roofit.sh if exported, otherwise default to xgboost path
BASEDIR_FIT="${BASEDIR_FIT:-${BASEDIR_ARRAYS_BDT}/${CAMPAIGN}_${YEAR}_xgboost}"
OUTPUTDIR="output/fit_results/${CAMPAIGN}_${YEAR}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKER_SCRIPT="${SCRIPT_DIR}/scripts/fit_roofit/template_worker.py"
CONDOR_DIR="${SCRIPT_DIR}/condor_templates/${CAMPAIGN}_${YEAR}"

mkdir -p "$OUTPUTDIR" "$CONDOR_DIR"/{configs,logs,output}

# ── step 1 – generate per-job JSON configs ────────────────────────────────
echo ""
echo "══════════════════════════════════════════════════════════════"
echo " Step 1 – Generate per-job configs"
echo "══════════════════════════════════════════════════════════════"

"$PY" - "$BASEDIR_FIT" "$TAGGER_JSON" "$CONDOR_DIR/configs" "$CONDOR_DIR/output" <<'PYEOF'
import sys, os, json, math
import ROOT
ROOT.gROOT.SetBatch(True)

indir, tagger_json, config_dir, output_dir = sys.argv[1:5]

# ---- classify files by key (must match Templated_btagEffFitter._classify_key) ----
def classify(fn):
    if "TTto2L2Nu" in fn:
        if "JESUp" in fn or "JESTotalUp" in fn:   return "mcjesup"
        if "JESDown" in fn or "JESTotalDown" in fn: return "mcjesdn"
        if "JERUp" in fn or "JERTotalUp" in fn:   return "mcjerup"
        if "JERDown" in fn or "JERTotalDown" in fn: return "mcjerdn"
        if "MT-175p5" in fn: return "mcmassup"
        if "MT-171p5" in fn: return "mcmassdn"
        if "TuneCP5Up" in fn:  return "mctuneup"
        if "TuneCP5Down" in fn: return "mctunedn"
        if "Hdamp-418" in fn:  return "mchdampup"
        if "Hdamp-158" in fn:  return "mchdampdn"
        return "mc"
    return "data"

with open(tagger_json) as fh:
    taggers = json.load(fh)
tagger_key = list(taggers.keys())[0]
tagger_def = taggers[tagger_key]

# group files
by_key = {}
for fn in sorted(os.listdir(indir)):
    if not fn.endswith(".root"):
        continue
    key = classify(fn)
    by_key.setdefault(key, []).append(os.path.join(indir, fn))

# count events per key (combined TChain per key)
key_events = {}
for key, files in by_key.items():
    ch = ROOT.TChain("Events")
    for fp in files:
        ch.Add(fp)
    key_events[key] = ch.GetEntries()
    ch.Reset()
    del ch

CHUNK_SIZE = 2_000_000
job_id = 0
jobs = []

for key in sorted(by_key):
    files = by_key[key]
    total = key_events[key]

    if total <= CHUNK_SIZE:
        cfg = dict(
            key=key, files=files, tagger=tagger_key, taggerDef=tagger_def,
            var="kindisc", varRange=[-1, 1],
            outfile=os.path.join(output_dir, f"templates_{key}_{job_id:03d}.root"),
            skip_events=0, max_events=0,
        )
        cfg_path = os.path.join(config_dir, f"job_{job_id:03d}.json")
        with open(cfg_path, "w") as fh:
            json.dump(cfg, fh, indent=2)
        jobs.append(dict(id=job_id, config=os.path.abspath(cfg_path), key=key, events=total))
        job_id += 1
    else:
        n_chunks = math.ceil(total / CHUNK_SIZE)
        per_chunk = math.ceil(total / n_chunks)
        for ic in range(n_chunks):
            skip = ic * per_chunk
            n_this = min(per_chunk, total - skip)
            cfg = dict(
                key=key, files=files, tagger=tagger_key, taggerDef=tagger_def,
                var="kindisc", varRange=[-1, 1],
                outfile=os.path.join(output_dir, f"templates_{key}_{job_id:03d}.root"),
                skip_events=skip, max_events=per_chunk,
            )
            cfg_path = os.path.join(config_dir, f"job_{job_id:03d}.json")
            with open(cfg_path, "w") as fh:
                json.dump(cfg, fh, indent=2)
            jobs.append(dict(id=job_id, config=os.path.abspath(cfg_path), key=key, events=n_this))
            job_id += 1

# write manifest
manifest = os.path.join(config_dir, "manifest.json")
with open(manifest, "w") as fh:
    json.dump(jobs, fh, indent=2)

# write job list for condor queue command (one config path per line)
queue_list = os.path.join(config_dir, "queue.txt")
with open(queue_list, "w") as fh:
    for j in jobs:
        fh.write(j["config"] + "\n")

print(f"\n  Created {len(jobs)} jobs:")
for j in jobs:
    print(f"    Job {j['id']:3d}  key={j['key']:<12s}  events={j['events']:>10,}")
print(f"\n  Manifest : {manifest}")
print(f"  Queue list: {queue_list}")
PYEOF

QUEUE_LIST="$CONDOR_DIR/configs/queue.txt"
MANIFEST="$CONDOR_DIR/configs/manifest.json"
NJOBS=$(wc -l < "$QUEUE_LIST")
echo ""
echo "  Total jobs to submit: $NJOBS"

# ── step 2 – write the condor wrapper + submit file ──────────────────────
echo ""
echo "══════════════════════════════════════════════════════════════"
echo " Step 2 – Write HTCondor submit files"
echo "══════════════════════════════════════════════════════════════"

# Wrapper script run by each condor job
cat > "$CONDOR_DIR/wrapper.sh" <<WEOF
#!/bin/bash
# Template worker wrapper for HTCondor
unset PYTHONHOME PYTHONPATH
source /cvmfs/sft.cern.ch/lcg/views/LCG_104/x86_64-el9-gcc13-opt/setup.sh

CONFIG="\$1"
echo "[\$(date)] Starting worker for config: \$CONFIG"
echo "[\$(date)] Hostname: \$(hostname)"

python3 ${WORKER_SCRIPT} --config "\$CONFIG"
EXIT_CODE=\$?

echo "[\$(date)] Worker finished with exit code \$EXIT_CODE"
exit \$EXIT_CODE
WEOF
chmod +x "$CONDOR_DIR/wrapper.sh"

# Condor submit file
cat > "$CONDOR_DIR/submit.sub" <<SEOF
universe       = vanilla
executable     = ${CONDOR_DIR}/wrapper.sh
arguments      = \$(config_path)

output         = ${CONDOR_DIR}/logs/\$(Cluster).\$(Process).out
error          = ${CONDOR_DIR}/logs/\$(Cluster).\$(Process).err
log            = ${CONDOR_DIR}/logs/condor.log

+RequestRuntime = 3600
RequestMemory   = 4000
RequestCpus     = 1

queue config_path from ${QUEUE_LIST}
SEOF

echo "  Wrapper : $CONDOR_DIR/wrapper.sh"
echo "  Submit  : $CONDOR_DIR/submit.sub"

# ── step 3 – submit ──────────────────────────────────────────────────────
echo ""
echo "══════════════════════════════════════════════════════════════"
echo " Step 3 – Submit to HTCondor"
echo "══════════════════════════════════════════════════════════════"

# Clean old logs
rm -f "$CONDOR_DIR"/logs/*.out "$CONDOR_DIR"/logs/*.err "$CONDOR_DIR"/logs/condor.log 2>/dev/null || true
# Clean old outputs
rm -f "$CONDOR_DIR"/output/templates_*.root 2>/dev/null || true

SUBMIT_OUTPUT=$(condor_submit "$CONDOR_DIR/submit.sub")
echo "$SUBMIT_OUTPUT"

# Extract cluster ID
CLUSTER_ID=$(echo "$SUBMIT_OUTPUT" | grep -oP 'cluster \K[0-9]+')
echo "  Cluster ID: $CLUSTER_ID"
echo "  Waiting for $NJOBS jobs to finish …"

# ── step 4 – wait ────────────────────────────────────────────────────────
echo ""
echo "══════════════════════════════════════════════════════════════"
echo " Step 4 – Wait for jobs"
echo "══════════════════════════════════════════════════════════════"

condor_wait "$CONDOR_DIR/logs/condor.log"
echo "  All jobs finished."

# Check for failures
N_OUTPUT=$(ls -1 "$CONDOR_DIR/output"/templates_*.root 2>/dev/null | wc -l)
echo "  Output files: $N_OUTPUT / $NJOBS"

if [[ "$N_OUTPUT" -lt "$NJOBS" ]]; then
  echo "  ⚠ WARNING: Some jobs may have failed. Check logs in $CONDOR_DIR/logs/"
  echo "  Checking error logs:"
  for errfile in "$CONDOR_DIR"/logs/*.err; do
    if [[ -s "$errfile" ]]; then
      echo "    $errfile:"
      tail -3 "$errfile" | sed 's/^/      /'
    fi
  done
fi

# ── step 5 – merge with hadd ─────────────────────────────────────────────
echo ""
echo "══════════════════════════════════════════════════════════════"
echo " Step 5 – Merge templates with hadd"
echo "══════════════════════════════════════════════════════════════"

TEMPLATE_FILE="$OUTPUTDIR/fit_templates_${TAGGER_KEY}.root"

hadd -f "$TEMPLATE_FILE" "$CONDOR_DIR/output"/templates_*.root
echo "  Merged template: $TEMPLATE_FILE"

# Quick sanity check
"$PY" -c "
import ROOT, sys
ROOT.gROOT.SetBatch(True)
f = ROOT.TFile.Open('$TEMPLATE_FILE')
keys = [k.GetName() for k in f.GetListOfKeys()]
n_nonzero = sum(1 for k in keys if f.Get(k).Integral() > 0)
print(f'  Histograms: {len(keys)} total, {n_nonzero} with entries')
for test in ['data_pass1_slice0', 'data_fail1_slice0', 'b_pass1_slice0', 'b_fail1_slice0']:
    h = f.Get(test)
    if h:
        print(f'    {test}: {h.Integral():.1f}')
    else:
        print(f'    {test}: MISSING')
f.Close()
"

echo ""
echo "══════════════════════════════════════════════════════════════"
echo " ✓ Template creation complete"
echo "══════════════════════════════════════════════════════════════"
