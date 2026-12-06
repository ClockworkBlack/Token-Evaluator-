n=$(cat data/*.csv | grep -v "^date" | awk -F, '$3!=""' | wc -l)
m=$(($(wc -l < out/merged.csv)-1))
echo $n $m
test $n -eq $m && ! grep -E " |,$" out/merged.csv
