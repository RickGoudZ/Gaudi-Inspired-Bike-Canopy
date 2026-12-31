#!/bin/bash
# The whole SolidWorks port of R08 with one command, unattended:   bash cad/port.sh            goes on where it stopped
#                                                                  bash cad/port.sh fresh      all steps again (finished parts are still skipped)
#                                                                  bash cad/port.sh from=rails that step and all after it
# Every step writes cad/log/<step>.log; a step that worked leaves cad/log/<step>.done and runs again only when one of its inputs is newer.
# Only ever starts, uses and stops a SolidWorks of its own (own.ps1). The first failed step stops the run.
cd "$(dirname "$0")/.." || exit 1
R="powershell -ExecutionPolicy Bypass -File"; PY=../R01/.venv/Scripts/python.exe; L=cad/log
export SW_OWN=1; unset SWPID
SETS=("Joints" "Clips and hangers" "Clamps" "Collars" "Rain skin" "Seals" "Drains")
STEPS=(export rails-data rest places panels rails)
for s in "${SETS[@]}"; do STEPS+=("import-$s"); done
STEPS+=("asm-Panels"); for s in "${SETS[@]}"; do STEPS+=("asm-$s"); done
STEPS+=("asm-Roof A R08" pictures)

mkdir -p $L cad/asm cad/pictures
forced="|"      # steps that run again whatever their stamp says
case "$1" in
  "") ;;
  fresh) for s in "${STEPS[@]}"; do forced+="$s|"; done ;;
  from=*) hit=0; for s in "${STEPS[@]}"; do [ "$s" = "${1#from=}" ] && hit=1; [ $hit = 1 ] && forced+="$s|"; done
          [ $hit = 1 ] || { printf 'no step %s. Steps:\n' "${1#from=}"; printf '  %s\n' "${STEPS[@]}"; exit 2; } ;;
  *) echo "port.sh [fresh | from=<step>]"; exit 2 ;;
esac
[ -x $PY ] || { echo "no Python at $PY"; exit 1; }
[ -f cad/asm/Frame.SLDPRT ] || { echo "cad/asm/Frame.SLDPRT is missing"; exit 1; }
mkdir cad/log/port.lock 2>/dev/null || { echo "port.sh runs already (if not: rmdir solidworks/R08/cad/log/port.lock)"; exit 1; }
quit() { $R cad/own.ps1 stop >/dev/null 2>&1; rmdir cad/log/port.lock 2>/dev/null; }
trap quit EXIT; trap 'exit 130' INT TERM

say() { echo "$(date '+%d %T')  $*"; }
die() { say "STOPPED at step '$1'. Log: solidworks/R08/$L/$1.log, last lines:"; tail -15 "$L/$1.log"; exit 1; }
# due <step> <input ...>: true when forced, when the step never worked, or when an input is newer than the last time it did
due() { local s=$1 m="$L/$1.done" f; shift; [[ $forced == *"|$s|"* ]] && return 0; [ -f "$m" ] || return 0; for f in "$@"; do [ "$f" -nt "$m" ] && return 0; done; return 1; }
# The stamp gets the time the step began: an input that changes while it runs counts as newer.
begin() { touch "$L/$1.begin"; : > "$L/$1.log"; say "$1"; }
end() { mv -f "$L/$1.begin" "$L/$1.done"; }
fresh_sw() {      # a new SolidWorks of our own: memory and graphics memory come back
  $R cad/own.ps1 stop; sleep 4; $R cad/own.ps1 start || return 1
  local i; for i in $(seq 60); do sleep 5; timeout 60 $R cad/run.ps1 Hi.cs 2>/dev/null | grep -q "ready True" && return 0; done
  echo "SolidWorks does not start"; return 1
}
cs() { local t=$1; shift; timeout "$t" $R cad/run.ps1 "$@"; }      # one C# script in our SolidWorks, at most t seconds

python_step() {   # python_step <step> <script> <input ...>
  local s=$1 script=$2; shift 2
  due "$s" "$script" "$@" || return 0
  $R cad/own.ps1 stop >/dev/null          # the geometry needs the memory
  begin "$s"; $PY "$script" >> "$L/$s.log" 2>&1 || die "$s"; end "$s"
}
python_step export cad_export.py out/make.json out/rims.z out/bare.z
python_step rails-data cad_rails.py plan.json late.json out/under.z
python_step rest cad_rest.py out/clamps.z out/under.z out/covers.z out/drains.z ../R06/mounted.json plan.json late.json cad_step.py cad_instances.py
begin places; $PY cad/places.py >> $L/places.log 2>&1 || die places; end places

begin panels; bash cad/panels.sh >> $L/panels.log 2>&1 || die panels
if [ ! -f $L/materials.done ] || [ -n "$(find cad/parts -name 'Panel *.SLDPRT' -newer $L/materials.done | head -1)" ]; then      # every body its material (panels that have it stay untouched)
  begin materials; { fresh_sw && cs 7200 Material.cs cad Panels; } >> $L/materials.log 2>&1 || die materials; rm -f $L/materials.begin; touch $L/materials.done
fi
# the stamp of this step gets the time of the newest panel part, so the Panels assembly is only made again when a part changed
touch -r "cad/parts/$(ls -t cad/parts | head -1)" $L/panels.begin; end panels

if due rails cad/rails.json cad/Rails.cs || [ ! -f cad/asm/Rails.SLDPRT ]; then
  begin rails; { fresh_sw && cs 3600 Rails.cs cad; } >> $L/rails.log 2>&1 || die rails; end rails
fi

for s in "${SETS[@]}"; do
  n="import-$s"; due "$n" "cad/place/$s.json" cad/Import.cs $L/rest.done || continue
  begin "$n"; : > cad/import.bad; again=0
  while :; do
    { fresh_sw && cs 7200 Import.cs cad "$s" 250; } > $L/import.batch 2>&1; rc=$?; cat $L/import.batch >> "$L/$n.log"
    if [ $rc != 0 ] && [ -s cad/import.bad ] && [ $again -lt 5 ]; then      # parts that came in open are written again, flatter and cleaner each time
      again=$((again + 1)); $R cad/own.ps1 stop > /dev/null; say "$n: written again: $(tr -d '\r' < cad/import.bad | paste -sd, -)"
      { $PY -c "import json, os; f = 'cad/tight.json'; q = json.load(open(f)) if os.path.exists(f) else {}; q.update({n: q.get(n, 0) + 1 for n in open('cad/import.bad').read().splitlines() if n}); json.dump(q, open(f, 'w'), indent=0)" && $PY cad_rest.py "$s"; } >> "$L/$n.log" 2>&1 || die "$n"
      : > cad/import.bad; continue
    fi
    [ $rc = 0 ] || die "$n"
    left=$(grep -o 'left [0-9]*,' $L/import.batch | tail -1 | tr -dc 0-9); [ -n "$left" ] || die "$n"
    [ "$left" = 0 ] && break; say "$n: left $left"
  done
  end "$n"
done

place() {   # place <name> <part folder> <input ...>
  local name=$1 parts=$2 n="asm-$1"; shift 2
  due "$n" "cad/place/$name.json" cad/Place.cs "$@" || [ ! -f "cad/asm/$name.SLDASM" ] || return 0
  begin "$n"; { fresh_sw && cs 14400 Place.cs cad "$parts" "$name"; } >> "$L/$n.log" 2>&1 || die "$n"; end "$n"
}
place Panels cad/parts $L/panels.done
for s in "${SETS[@]}"; do place "$s" cad/lib "$L/import-$s.done"; done
subs=("$L/asm-Panels.done"); for s in "${SETS[@]}"; do subs+=("$L/asm-$s.done"); done
place "Roof A R08" cad/asm cad/asm/Frame.SLDPRT cad/asm/Rails.SLDPRT "${subs[@]}"

if due pictures "$L/asm-Roof A R08.done" cad/Shot.cs; then
  begin pictures; top="cad/asm/Roof A R08.SLDASM"
  { fresh_sw && cs 3600 Shot.cs "$top" cad/pictures/overview.bmp iso plain by=1.15 && cs 3600 Shot.cs "$top" cad/pictures/below.bmp isobottom plain by=1.15 \
    && cs 3600 Shot.cs "$top" cad/pictures/seam.bmp iso "$(cat $L/seam.txt)"; } >> $L/pictures.log 2>&1 || die pictures
  end pictures
fi
say "done: cad/asm/Roof A R08.SLDASM, pictures in cad/pictures"
