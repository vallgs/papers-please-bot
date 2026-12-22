#!/bin/zsh
# événements importants du bot + alerte si le journal reste muet 100 s ou répète les mêmes secours (boucle)
cd "$(dirname $0)/.."
L=mac/captures/run_last.log
( tail -n 0 -F $L 2>/dev/null | grep -E --line-buffered "=== JOUR|JETON|spéciale|réclamé|APPARTEMENT : classe|: donné|montre |argent |photo rendue|passeport de Wens|mot d'amour|TASException|Error|TERMINÉES|ARRÊT|calls" ) &
( tail -n 0 -F $L 2>/dev/null | awk '/tendu à l.entrant|refusé, mis de côté|on abandonne ce don|non rendu en/ {n++; if (n==25) {print "BOUCLE ? 25 secours depuis le dernier entrant"; fflush()}} /==- Person -==/ {n=0}' ) &
alerted=0
while true; do
  sleep 10; age=$(( $(date +%s) - $(stat -f %m $L) ))
  if (( age > 100 && alerted == 0 )); then echo "MUET depuis ${age}s : $(tail -1 $L)"; alerted=1; fi
  (( age < 60 )) && alerted=0
done
