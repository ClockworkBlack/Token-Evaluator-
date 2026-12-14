import re,sys
spec=open('/home/user/Token-Evaluator-/work/eval-expansion/design/EXPANSION-SPEC.md').read()
fam,secnum,claimkey=sys.argv[1],sys.argv[2],sys.argv[3]
def section(n):
    m=re.search(r'^## %s\. .*?(?=^## \d+\. )'%re.escape(n),spec,re.S|re.M); return m.group(0)
sec=section(secnum)
paras=re.split(r'\n(?=\*\*|### )',sec)
keep=[p.strip() for p in paras if re.match(r'\*\*(Answer|Grader)\b',p)]
s8=section('8'); s81=re.search(r'### 8\.1.*?(?=### 8\.2)',s8,re.S).group(0)
claims=[l for l in section('10').splitlines() if l.startswith('| '+claimkey+' |')]
out=f"# Solver packet: {fam}\n\nYou get ONLY this packet and the exported prompts. Never open tests/tier4-ladder/fam_*.py or EXPANSION-SPEC.md.\n\n## Answer and grader paragraphs (spec section {secnum})\n\n"+"\n\n".join(keep)+"\n\n## Scoring rule (spec 8.1)\n\n"+s81.strip()+"\n\n## Claims to confirm beyond the answer (spec 10.2)\n\n| family | claims |\n|---|---|\n"+"\n".join(claims)+"\n"
open(sys.argv[4],'w').write(out); print(sys.argv[4], len(keep),'paras', len(claims),'claims')
