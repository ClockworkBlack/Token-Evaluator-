set -e
cd /tmp/tbr-e2e-vj9zi3c2/task
awk -F, 'NR>1{t+=$4*$5} END{printf "awk total %.0f\n", t}' handoff/work/clean_full.csv
awk -F, 'NR>1{m+=$2} END{print "monthly sum (rounded rows)", m}' out/monthly.csv
[ "$(tail -n +2 out/top_skus.csv | wc -l)" -eq 10 ]
tail -n +2 out/top_skus.csv | cut -d, -f2 | sort -rn -c
for r in North South West; do awk -F, -v r=$r 'NR>1 && $1==r{t+=$4*$5} END{printf "%s %.0f\n", r, t}' handoff/work/clean_full.csv; done
cat handoff/work/region_totals.csv
