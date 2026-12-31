#!/bin/bash
# The whole chain after under.py, in the right order. Stops at the first script that fails. From solidworks/R08:  bash loop/chain.sh [first step]
P=../R01/.venv/Scripts/python.exe; B="C:/Program Files/Blender Foundation/Blender 5.2/blender.exe"; from=${1:-mount}; on=0
step() { [ "$1" = "$from" ] && on=1; [ $on = 1 ] || return 0; shift; local n=$1; shift; echo "== $n $(date +%T)"; "$@" > "loop/$n.log" 2>&1 || { echo "FAILED $n"; tail -5 "loop/$n.log"; exit 1; }; }
step mount   mount   $P mount.py
step splits  splits  $P strength.py --quiet --splits
step rims    rims    $P rims.py
step covers  covers  $P covers.py
step studs   studs   $P studs.py
step strength strength $P strength.py --quiet
step numbers numbers $P loop/write_numbers.py
step bom     bom     $P bom.py
step fabricate fabricate $P fabricate.py
step cadrest cadrest $P cad_rest.py
step clampway clampway $P clampway.py
step supports supports $P supports.py
step papers  papers  $P papers.py
step model   model   "$B" -b --python-exit-code 3 --python model.py
step renders renders "$B" -b --python-exit-code 3 --python renders.py
echo "== done $(date +%T)"; grep -h "OVER\|taken out\|no free way\|no way" loop/mount.log loop/studs.log loop/strength.log | cut -c1-200
