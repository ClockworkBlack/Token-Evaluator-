import subprocess,sys
# usage: run_fam.py family script levels... -- extra args
fam=sys.argv[1];script=sys.argv[2]
sep=sys.argv.index('--')
levels=sys.argv[3:sep];extra=sys.argv[sep+1:]
def run(cmd,to=1500):
    try:
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=to)
        print(' '.join(cmd),'->',r.stdout.strip()[-500:],r.stderr.strip()[-500:],flush=True)
    except subprocess.TimeoutExpired:
        print(' '.join(cmd),'TIMEOUT',flush=True)
for k in levels:
    run(['python3',script,k]+extra)
    run(['python3','%s/check.py'%fam,'%s/level%s.json'%(fam,k),'%s/solution_level%s.json'%(fam,k)])
