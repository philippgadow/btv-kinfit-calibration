#!/bin/bash
# Local test script for sf_ttdilep_kin workflow across all campaigns.
#
# Usage:
#   ./01_run_sf_ttbar_kin_localtest.sh [CAMPAIGN]
#
# CAMPAIGN (default: Summer24):
#   Run-2 UL:  2016preVFP-UL  2016postVFP-UL  2017-UL  2018-UL
#   Run-3:     Summer22  Summer22EE  Summer23  Summer23BPix  Summer24  Prompt25
#   Shortcuts: run2 (loops all UL), run3 (loops all Run-3), all (loops everything)

CAMPAIGN="${1:-Summer24}"
WORKFLOW=sf_ttdilep_kin
GRID_PROXY=$HOME/x509up_u`id -u`
TTBAR_REWEIGHTS=full
SELECTION_MODIFIER="" # default (choose this for normal scale factors)
# SELECTION_MODIFIER="lowpt" # special scale factors for jets starting at 15 GeV

# ---------- per-campaign JSON and year lookup ----------
get_config() {
    local camp="$1"
    case "$camp" in
        2016preVFP-UL)  JSON="metadata/test_sfbttkinfit_2016preVFP-UL.json";  YEAR=2016 ;;
        2016postVFP-UL) JSON="metadata/test_sfbttkinfit_2016postVFP-UL.json"; YEAR=2016 ;;
        2017-UL)        JSON="metadata/test_sfbttkinfit_run2.json";            YEAR=2017 ;;
        2018-UL)        JSON="metadata/test_sfbttkinfit_2018-UL.json";         YEAR=2018 ;;
        Summer22)       JSON="metadata/test_sfbttkinfit_Summer22.json";     YEAR=2022 ;;
        Summer22EE)     JSON="metadata/test_sfbttkinfit_Summer22EE.json";   YEAR=2022 ;;
        Summer23)       JSON="metadata/test_sfbttkinfit_Summer23.json";     YEAR=2023 ;;
        Summer23BPix)   JSON="metadata/test_sfbttkinfit_Summer23BPix.json"; YEAR=2023 ;;
        Summer24)       JSON="metadata/test_sfbttkinfit_Summer24.json";     YEAR=2024 ;;
        Prompt25)       JSON="metadata/test_sfbttkinfit_run3.json";         YEAR=2025 ;;
        *)
            echo "ERROR: Unknown campaign '$camp'" >&2
            echo "Valid: 2016preVFP-UL 2016postVFP-UL 2017-UL 2018-UL Summer22 Summer22EE Summer23 Summer23BPix Summer24 Prompt25" >&2
            exit 1
            ;;
    esac
}

run_campaign() {
    local camp="$1"
    get_config "$camp"
    echo ""
    echo "=========================================================="
    echo "  Testing campaign: $camp  (year=$YEAR)"
    echo "  JSON: $JSON"
    echo "=========================================================="
    # Copy JSON from parent metadata/ to BTVNanoCommissioning/metadata/ (run_campaign() is called from BTVNanoCommissioning/).
    cp ../"$JSON" metadata/

    python runner.py \
        --workflow  "$WORKFLOW" \
        --json      "$JSON" \
        --campaign  "$camp" \
        --year      "$YEAR" \
        --voms      "$GRID_PROXY" \
        --overwrite \
        --workers   4 \
        --max       10 \
        --isArray \
        --isSyst=all \
        --skipbadfiles \
        --ttbar-reweights "$TTBAR_REWEIGHTS" \
        --selectionModifier="$SELECTION_MODIFIER"
    local rc=$?
    if [[ $rc -ne 0 ]]; then
        echo "FAILED: $camp (exit $rc)" >&2
    else
        echo "PASSED: $camp"
    fi
    return $rc
}

# ---------- expand shortcut aliases ----------
ALL_UL_CAMPAIGNS=(2016preVFP-UL 2016postVFP-UL 2017-UL 2018-UL)
ALL_RUN3_CAMPAIGNS=(Summer22 Summer22EE Summer23 Summer23BPix Summer24 Prompt25)
ALL_CAMPAIGNS=("${ALL_UL_CAMPAIGNS[@]}" "${ALL_RUN3_CAMPAIGNS[@]}")

cd BTVNanoCommissioning

FAILED=()

case "$CAMPAIGN" in
    run2)
        for camp in "${ALL_UL_CAMPAIGNS[@]}"; do
            run_campaign "$camp" || FAILED+=("$camp")
        done
        ;;
    run3)
        for camp in "${ALL_RUN3_CAMPAIGNS[@]}"; do
            run_campaign "$camp" || FAILED+=("$camp")
        done
        ;;
    all)
        for camp in "${ALL_CAMPAIGNS[@]}"; do
            run_campaign "$camp" || FAILED+=("$camp")
        done
        ;;
    *)
        run_campaign "$CAMPAIGN" || FAILED+=("$CAMPAIGN")
        ;;
esac

cd -

# ---------- summary ----------
if [[ ${#FAILED[@]} -gt 0 ]]; then
    echo ""
    echo "SUMMARY: ${#FAILED[@]} campaign(s) FAILED: ${FAILED[*]}"
    exit 1
else
    echo ""
    echo "SUMMARY: All campaigns PASSED."
fi
