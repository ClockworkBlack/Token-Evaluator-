set -e
cd /tmp/tbr-e2e-vj9zi3c2/task
tot=0; miss=0
for f in data/north.csv "data/south region.csv" data/west.csv; do
  tot=$((tot+$(tail -n +2 "$f" | wc -l)))
  miss=$((miss+$(tail -n +2 "$f" | awk -F, '$3 ~ /^[ \t]*$/' | wc -l)))
done
kept=$(tail -n +2 out/merged.csv | wc -l)
echo "source rows=$tot missing_units=$miss expected_kept=$((tot-miss)) merged_rows=$kept"
[ "$kept" -eq $((tot-miss)) ]
awk -F, 'NR>1 && ($4=="" || $5 !~ /^[0-9]+$/) {bad++} END{print "bad rows:",bad+0; exit bad>0}' out/merged.csv
echo "regions: $(tail -n +2 out/merged.csv | cut -d, -f1 | sort | uniq -c | tr '\n' ' ')"
[ "$(tail -n +2 out/merged.csv | cut -d, -f1 | sort -u | tr '\n' ,)" = "North,South,West," ]
