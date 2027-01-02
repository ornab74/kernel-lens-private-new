"""Line protocol with exact-byte replies and deadlines, used for testing generated applications."""
import os
from select import select
import subprocess
from time import monotonic,perf_counter_ns

from shared import check,sha


def transcript(turns):
    """Input and expected output each omit one final LF per turn."""
    check(isinstance(turns,(tuple,list)),"expected a list of turns")
    result = []
    size_in = size_out = 0
    for row in turns:
        check(isinstance(row,(tuple,list)) and len(row)==2 and all(isinstance(x,str) for x in row),
              "each turn must be [command, expected response]")
        x,y = tuple(s.encode("utf-8") for s in row)
        check(b"\r" not in x and b"\n" not in x and len(x)<=65535,"expected a single command line")
        x,y = x+b"\n",y+b"\n"
        size_in+=len(x)
        size_out+=len(y)
        check(size_in<=16*1024**2 and size_out<=32*1024**2,"transcript exceeds machine limits")
        result.append((x,y))
    return result


def flatten(rows,unterminated=False):
    data = b"".join(x for x,_ in rows)
    if unterminated and rows:
        check(rows[-1][0]!=b"\n","an empty last command needs LF")
        data = data[:-1]
    return data,b"".join(y for _,y in rows)


def receipt(rows):
    x,y = flatten(rows)
    return dict(commands=len(rows),input=sha(x),expected=sha(y),size=len(x),length=len(y))


class Miss(ValueError):
    """At most one bounded, user-supplied command's actual output."""

    def __init__(self,index,reason,observed=b""):
        super().__init__(reason)
        self.index = index
        self.observed = observed[:256]


def remaining(deadline,index):
    remaining = deadline-monotonic()
    if remaining<=0:
        raise Miss(index,"response timeout")
    return remaining


def transfer(p,index,x,y,fragment,timeout):
    """Wait for all reply bytes before writing any of the next command."""
    start = perf_counter_ns()
    end = monotonic()+timeout
    out_fd,in_fd = p.stdout.fileno(),p.stdin.fileno()
    if fragment:
        line = x[:-1]+b"\r\n"
        first = max(1,len(line)//2)
        pieces = (line[:first],line[first:-1],line[-1:])
    else:
        pieces = (x,)
    for part in pieces:
        rest = memoryview(part)
        while rest:
            pending = select([],[in_fd],[],remaining(end,index))[1]
            if not pending:
                raise Miss(index,"not accepting command input")
            try:
                sent = os.write(in_fd,rest)
            except BlockingIOError:
                continue
            except BrokenPipeError as error:
                raise Miss(index,"exited early") from error
            rest = rest[sent:]
    output = bytearray()
    while len(output)<len(y):
        if not select([out_fd],[],[],remaining(end,index))[0]:
            raise Miss(index,"response timeout",bytes(output))
        data = os.read(out_fd,65536)
        if not data:
            raise Miss(index,"exited without a complete reply",bytes(output))
        pos = len(output)
        output.extend(data)
        if y[pos:pos+len(data)]!=data:
            raise Miss(index,"different reply",bytes(output))
    return perf_counter_ns()-start


def check_pipe(path,rows,*,fragment=False,timeout=4):
    """Only call on a freshly generated and independently decoded program or checked rebuild."""
    tick = perf_counter_ns()
    samples = []
    with subprocess.Popen([path],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                          env={"LC_ALL":"C"},bufsize=0) as proc:
        try:
            os.set_blocking(proc.stdin.fileno(),False)
            for i,(x,y) in enumerate(rows):
                samples.append(transfer(proc,i,x,y,fragment,timeout))
            proc.stdin.close()
            proc.stdin = None
            try:
                tail,err = proc.communicate(timeout=timeout)
            except subprocess.TimeoutExpired as exc:
                raise Miss(len(rows),"did not exit at EOF") from exc
            if proc.returncode or tail or err:
                raise Miss(len(rows),f"unexpected tail or status {proc.returncode}",tail)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)
    return samples,perf_counter_ns()-tick


def observe(path,rows,*,fragment=False,timeout=4):
    try:
        samples,wall = check_pipe(path,rows,fragment=fragment,timeout=timeout)
    except Miss as result:
        return dict(ok=False,index=result.index,reason=str(result),
                    preview=result.observed.decode("utf-8","backslashreplace")),None
    return dict(ok=True,**receipt(rows)),(samples,wall)
