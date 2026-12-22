#!/bin/sh
# usage: run_matrix.sh ISO PREFIX BOOTS "MEMS" [extra vmrun args]
iso=$1; prefix=$2; boots=$3; mems=$4; shift 4
for mem in $mems; do
  b=1
  while [ "$b" -le "$boots" ]; do
    label="$prefix-${mem}m-b$b"
    rm -rf "/work/results/$label"
    diag=""; [ "$b" -eq "$boots" ] && diag="--diag"
    cp /work/vm/usb.img "/work/vm/usb-$label.img"
    timeout 2400 python3 /work/vm/vmrun.py --iso "$iso" --mem "$mem" --label "$label" --idle 300 $diag \
        --usb "/work/vm/usb-$label.img" "$@" >> "/work/results/$prefix.jsonl" 2>>"/work/results/$prefix.err"
    rm -f "/work/vm/usb-$label.img"
    b=$((b + 1))
  done
done
echo DONE >> "/work/results/$prefix.jsonl"
