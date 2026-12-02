#!/bin/bash
# Quick local test of the sf_ttdilep_kin workflow (Summer24, 2024) on one data
# and one ttbar file (metadata/test_sfbttkinfit_Summer24.json), max 10 chunks.
#
# Usage:
#   bash 01_run_sf_ttbar_kin_localtest.sh

CAMPAIGN=Summer24
YEAR=2024
WORKFLOW=sf_ttdilep_kin
JSON="metadata/test_sfbttkinfit_Summer24.json"

cd BTVNanoCommissioning
# runner.py is started from BTVNanoCommissioning/ and expects the JSON there.
cp ../"$JSON" metadata/

python runner.py \
    --workflow  "$WORKFLOW" \
    --json      "$JSON" \
    --campaign  "$CAMPAIGN" \
    --year      "$YEAR" \
    --overwrite \
    --workers   4 \
    --max       10 \
    --isArray \
    --isSyst=False \
    --skipbadfiles
rc=$?
cd - > /dev/null

if [[ $rc -ne 0 ]]; then
    echo "FAILED: local test (exit $rc)" >&2
    exit $rc
fi
echo "PASSED: local test"
