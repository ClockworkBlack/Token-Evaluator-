import os, sys, signal
pats = sys.argv[1:]
me = os.getpid()
for pid in os.listdir('/proc'):
    if not pid.isdigit() or int(pid) == me: continue
    try:
        cmd = open(f'/proc/{pid}/cmdline', 'rb').read().replace(b'\0', b' ').decode()
    except Exception:
        continue
    for p in pats:
        if p in cmd and 'killpat' not in cmd:
            print('kill', pid, cmd)
            try: os.kill(int(pid), signal.SIGKILL)
            except Exception as e: print(e)
            break
