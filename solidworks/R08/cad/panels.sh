#!/bin/bash
# All panels as native SolidWorks parts, 20 at a time in a SolidWorks of our own that starts fresh for each batch (windows keep graphics memory).
#   bash cad/panels.sh          skips panels that are done and newer than their recipe; a panel that fails twice is left out and the script fails
cd "$(dirname "$0")/.." || exit 1
R="powershell -ExecutionPolicy Bypass -File"; export SW_OWN=1; unset SWPID
good() { [ -f "cad/parts/Panel $1.SLDPRT" ] && [ ! "cad/panels/$1.json" -nt "cad/parts/Panel $1.SLDPRT" ]; }
ls cad/panels/*.json >/dev/null 2>&1 || { echo "no panel recipes in cad/panels"; exit 1; }
: > cad/panels.bad; : > cad/panels.once
while :; do
  todo=(); for f in cad/panels/*.json; do k=$(basename "$f" .json); good "$k" || grep -qx "$k" cad/panels.bad || todo+=("$k"); done
  [ ${#todo[@]} = 0 ] && break; echo "$(date +%T) left ${#todo[@]}"
  $R cad/own.ps1 stop; sleep 4; $R cad/own.ps1 start; ok=0; for i in $(seq 60); do sleep 5; timeout 60 $R cad/run.ps1 Hi.cs 2>/dev/null | grep -q "ready True" && { ok=1; break; }; done; [ $ok = 1 ] || { echo "SolidWorks does not start"; exit 1; }
  b=("${todo[@]:0:20}"); timeout 7200 $R cad/run.ps1 Panel.cs cad "${b[@]}" 2>&1 | cut -c1-200 | tee cad/batch.log
  for k in "${b[@]}"; do good "$k" && continue; if grep -qx "$k" cad/panels.once; then echo "$k" >> cad/panels.bad; else echo "$k" >> cad/panels.once; fi; done
done
[ -s cad/panels.bad ] && { echo "FAILED panels: $(tr '\n' ' ' < cad/panels.bad)"; exit 1; }
echo "all panels are there"
