# SPDX-License-Identifier: GPL-2.0-only
"""Immutable helpers for a prospective optimization on the fourteen-fix kernel."""
import hashlib,importlib.util,json,os,shutil,sys,tempfile,time
from pathlib import Path

HERE=Path(__file__).resolve().parent
LAB=HERE.parents[2]
PREVIOUS=HERE.parents[1]/'throughput/batch'
EXPANDED=HERE.parents[1]/'expanded'
OUT=Path('/workspace/output/kernel-system/hyperscale/kernel')
WORK=Path('/workspace/scratch/kernel-system/hyperscale')
BUILDS=WORK/'builds'
OPTIMIZATION=OUT.parent/'optimization'
PRIOR_BUILDS=Path('/workspace/scratch/kernel-system/throughput/builds')
PRIOR_OUTPUT=Path('/workspace/output/kernel-system/throughput/batch')
CONTRACTS=Path('/workspace/scratch/kernel-system/throughput/contracts-01')
RUNTIME=Path('/workspace/scratch/kernel-system/r2')
SOURCE_ARCHIVE=Path('/workspace/scratch/kernel-system/verified-repairs/linux-6.12.122.tar.xz')
CACHE_DIR=Path('/workspace/scratch/kernel-system/throughput')
TARGETS=['fs/proc/task_mmu.c','fs/seq_file.c','net/ipv4/proc.c']
TARGET_OBJECTS=['fs/proc/task_mmu.o','fs/seq_file.o','net/ipv4/proc.o']
_path=list(sys.path)
sys.path.insert(0,str(PREVIOUS));import export_build as prior
sys.path.insert(0,str(LAB/'tools'));import run as guest
sys.path.insert(0,str(EXPANDED));import kunit_clock
sys.path[:]=_path

def check(value,message):
 if not value:raise ValueError(message)
def load(path):return json.loads(Path(path).read_text())
def sha(path):
 with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()
def save(path,value):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
 if path.exists():check(load(path)==value,'different immutable record: '+str(path));return
 fd,temporary=tempfile.mkstemp(prefix='.'+path.name+'-',dir=path.parent)
 try:
  with os.fdopen(fd,'w') as f:json.dump(value,f,indent=2,sort_keys=True,allow_nan=False);f.write('\n');f.flush();os.fsync(f.fileno())
  try:os.link(temporary,path)
  except FileExistsError:check(load(path)==value,'concurrent record differs')
 finally:os.unlink(temporary)
def copy(source,destination,hardlink=False):
 source=Path(source);destination=Path(destination);destination.parent.mkdir(parents=True,exist_ok=True)
 if destination.exists():check(sha(source)==sha(destination),'different immutable copy: '+str(destination));return
 if hardlink:
  try:os.link(source,destination);return
  except OSError:pass
 shutil.copyfile(source,destination)
def snapshot(owner,names):
 paths={name:HERE/name for name in names}
 paths.update({'common.py':HERE/'common.py','previous-export.py':PREVIOUS/'export_build.py','previous-build.py':EXPANDED/'build.py','run.py':LAB/'tools/run.py','kunit_clock.py':EXPANDED/'kunit_clock.py'})
 result={}
 for name,path in paths.items():copy(path,OUT/'programs'/owner/name);result[name]=dict(source=str(path),sha256=sha(path))
 save(OUT/(owner+'-programs.json'),result);return result
def wait_json(path):
 while True:
  try:return load(path)
  except (FileNotFoundError,json.JSONDecodeError):
   log=WORK/'build.log'
   if log.exists() and 'Traceback (most recent call last)' in log.read_text():raise RuntimeError('kernel build failed; retained '+str(log))
   time.sleep(5)
def source_contract_binding(source,meta=None):
 proof=load(CONTRACTS/'verified.json');record=load(CONTRACTS/'cifs_release/probes.json')
 check(proof['script']==sha(CONTRACTS/'script-used.py') and proof['template']==sha(PREVIOUS/'probes.c.in'),'retained contract code changed')
 check(record['passed']==40 and all(v==0 for v in record['masks'].values()),'old forty contracts not accepted')
 for name,h in {**record['source'],**record['helpers']}.items():check(sha(source/name)==h,'old security contract source changed: '+name)
 if meta is not None:check(all(meta['source'].get(name)==h for name,h in record['source'].items()),'contract source not bound to exported kernel')
 return dict(proof_sha256=sha(CONTRACTS/'verified.json'),harness_sha256=record['harness'],source=record['source'],helpers=record['helpers'],cases=40,masks=record['masks'],scope='Retained authored local-state contracts; not full failure-path reproduction')
def trial(folder,image,mode,jobs):
 d=load(folder/'trial.json');check(d['mode']==mode and d['image']==image and d['cpus']==1,'trial role/image')
 for name,h in d['artifacts'].items():check(sha(folder/name)==h,'raw artifact changed')
 parsed=guest.validate((folder/'serial.txt').read_text(errors='replace'),['noop',*jobs],mode,folder)
 fields=['passed','suites','skipped'] if mode=='kunit' else ['cases','checks']
 check(all(parsed[k]==d[k] for k in fields),'raw parse differs')
 return d
