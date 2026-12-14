import subprocess,sys
def run(cmd,to=300):
    try:
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=to)
        print(' '.join(cmd),'->',r.stdout.strip(),r.stderr.strip()[-300:],flush=True)
    except subprocess.TimeoutExpired:
        print(' '.join(cmd),'TIMEOUT',flush=True)
for k in (1,2,3):
    run(['python3','work/p1_mitm.py',str(k)])
    run(['python3','p1/check.py','p1/level%d.json'%k,'p1/solution_level%d.json'%k])
for k in (1,2,3,4):
    run(['python3','work/p3_rho.py',str(k)],600)
    run(['python3','p3/check.py','p3/level%d.json'%k,'p3/solution_level%d.json'%k])
