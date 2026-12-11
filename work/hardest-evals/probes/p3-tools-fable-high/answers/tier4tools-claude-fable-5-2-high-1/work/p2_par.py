import subprocess,sys
tl=sys.argv[1]
jobs=[(5,1),(5,2),(5,10),(5,13),(6,1),(6,10)]
ps=[(k,s,subprocess.Popen(['python3','work/p2_solve2.py',str(k),tl,str(s)],stdout=open('work/p2_%d_%d.log'%(k,s),'w'),stderr=subprocess.STDOUT)) for k,s in jobs]
for k,s,p in ps:
    p.wait()
for k in (5,6):
    r=subprocess.run(['python3','p2/check.py','p2/level%d.json'%k,'p2/solution_level%d.json'%k],capture_output=True,text=True)
    print(k,r.stdout.strip(),flush=True)
