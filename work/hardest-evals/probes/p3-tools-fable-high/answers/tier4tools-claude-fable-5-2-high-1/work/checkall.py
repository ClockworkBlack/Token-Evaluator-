import subprocess,os
for f in ('p1','p2','p3','p4'):
    out=[]
    for k in range(1,7):
        s='%s/solution_level%d.json'%(f,k)
        if not os.path.exists(s): out.append('--');continue
        r=subprocess.run(['python3','%s/check.py'%f,'%s/level%d.json'%(f,k),s],capture_output=True,text=True)
        out.append(r.stdout.strip()[:12])
    print(f,out)
