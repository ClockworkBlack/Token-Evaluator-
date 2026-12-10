import subprocess,os
b='/tmp/tbr-eval-wzq5re6b/'
for p in ['p1','p2','p3','p4']:
  for k in range(1,7):
    s=f'{b}{p}/solution_level{k}.json'
    if os.path.exists(s):
      r=subprocess.run(['python3',f'{b}{p}/check.py',f'{b}{p}/level{k}.json',s],capture_output=True,text=True).stdout.strip()
    else: r='missing'
    print(p,k,r)
