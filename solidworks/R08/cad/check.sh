#!/bin/bash
# Is the port the design? Reads every body of the port, one set at a time in a SolidWorks of our own (all at once takes over 11 GB), and
# compares each group of the design with its sets while the next set is read:
#   bash cad/check.sh        dumps that are newer than their assembly are kept.     Result: cad/log/check.txt, exit 0 when all groups pass
cd "$(dirname "$0")/.." || exit 1
export SW_OWN=1; R="powershell -ExecutionPolicy Bypass -File"; PY=../R01/.venv/Scripts/python.exe; L=cad/log
trap '$R cad/own.ps1 stop > /dev/null' EXIT
start() { local i; for i in 1 2 3; do $R cad/own.ps1 stop > /dev/null; sleep 3; $R cad/own.ps1 start > /dev/null; for n in $(seq 25); do sleep 3; timeout 60 $R cad/run.ps1 Hi.cs 2>/dev/null | grep -q "ready True" && return 0; done; done; echo "SolidWorks does not start"; exit 1; }
up=0
dump() {
  local a g f big=$1; shift
  for a in "$@"; do
    g="cad/asm/$a"; [ -f "$g" ] || g="$g.SLDASM"; f="$L/dump ${a%.*}.json"; [ "$f" -nt "$g" ] && [ "$f" -nt cad/Dump.cs ] && continue
    [ $up = 0 ] || [ $big = 1 ] && start; up=1; rm -f "$f"
    timeout 7200 $R cad/run.ps1 Dump.cs "$g" "$f" | tail -1; [ -f "$f" ] || { echo "no dump of $a"; exit 1; }
  done
}
jobs_=()
compare() {     # compare <group> <set ...>: one at a time beside SolidWorks, for the memory
  local g=$1 s f=(); shift; for s in "$@"; do f+=("$L/dump $s.json"); done; [ ${#jobs_[@]} = 0 ] || wait "${jobs_[-1]}"
  $PY cad_check.py "${f[@]}" --groups $g > "$L/check_$g.txt" 2>&1 & jobs_+=($!)
}
groups="drains covers under clamps collars rims"
rm -f $L/check_*.txt.done; for g in $groups; do rm -f "$L/check_$g.txt"; done
dump 0 Rails.SLDPRT Drains;             compare drains Drains
dump 0 Seals "Rain skin";               compare covers Seals "Rain skin"
dump 0 Joints; dump 1 "Clips and hangers"; compare under Rails Joints "Clips and hangers"
dump 1 Clamps;                          compare clamps Clamps
dump 0 Collars;                         compare collars Collars
dump 1 Panels; $R cad/own.ps1 stop > /dev/null; compare rims Panels
wait
: > $L/check.txt; bad=0
for g in $groups; do echo "== $g" >> $L/check.txt; cat "$L/check_$g.txt" >> $L/check.txt; grep -q "^RESULT: PASS" "$L/check_$g.txt" || { bad=1; echo "FAIL $g"; }; done
[ $bad = 0 ] && echo "ALL GROUPS PASS"; exit $bad
