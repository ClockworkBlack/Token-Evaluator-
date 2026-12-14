import os,time,signal,sys
# monitor for N seconds; kill largest p2 process if MemAvailable < 2.5GB
end=time.time()+float(sys.argv[1])
while time.time()<end:
  avail=int([l for l in open('/proc/meminfo') if l.startswith('MemAvailable')][0].split()[1])
  procs=[]
  for p in os.listdir('/proc'):
    if p.isdigit():
      try:
        cmd=open('/proc/'+p+'/cmdline','rb').read().replace(b'\0',b' ').decode()
        if cmd.startswith('python3 work/p2'):
          rss=int([l for l in open('/proc/'+p+'/status') if l.startswith('VmRSS')][0].split()[1])
          procs.append((rss,int(p),cmd))
      except Exception: pass
  if avail<2500000 and procs:
    procs.sort(); r,p,c=procs[-1]; print('kill',c,r,flush=True); os.kill(p,signal.SIGTERM)
  if not os.path.exists('/tmp/tbr-eval-wzq5re6b/p2/solution_level5.json')==False and not os.path.exists('/tmp/tbr-eval-wzq5re6b/p2/solution_level6.json')==False: break
  time.sleep(5)
print('avail',avail,[(r,c) for r,p,c in procs])
