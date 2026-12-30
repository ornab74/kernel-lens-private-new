#!/usr/bin/env python3
"""Wait for the frozen fresh-pair study, then execute its complete artifact audit."""
import fcntl,subprocess as sp,time
from common import *

def run():
 OUT.mkdir(parents=True,exist_ok=True);lock=(OUT/'finish.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 snapshot('finish',['finish_pair.py'])
 while not (OUT/'execution-summary.json').exists():
  for name in ['build.log','evaluate.log']:
   p=WORK/name
   if p.exists() and 'Traceback (most recent call last)' in p.read_text():raise RuntimeError('workflow failed; retained '+str(p))
  time.sleep(5)
 with (WORK/'report.log').open('a') as f:sp.run([sys.executable,HERE/'report_pair.py'],stdout=f,stderr=sp.STDOUT,check=True)
 print('COMPLETE fresh paired kernel optimization and full evidence audit',flush=True)
if __name__=='__main__':run()
