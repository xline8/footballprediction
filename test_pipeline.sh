#!/bin/bash
# Full pipeline end-to-end test
# Jalankan: bash test_pipeline.sh
set -e
PY=.venv/bin/python

echo "=== 1. Corner Model (--predict) ==="
$PY model_corners_v3.py --predict

echo "=== 2. DC/BTTS Model ==="
$PY predict_upcoming_refactored.py

echo "=== 3. TA Model ==="
$PY ta_model.py --run

echo "=== 4. Validation ==="
$PY -c "
import csv
bp = list(csv.DictReader(open('predictions_upcoming.csv')))
bpd = [r for r in bp if not r.get('ph_dc')]
print(f'Predictions: {len(bp)} rows, {len(bpd)} without ph_dc')
assert len(bp) > 0
print('✅ All outputs generated successfully')
"

echo "=== Pipeline test complete ==="
