"""Reference applications. These readers are absent from the generation entry point."""
from bisect import bisect_left,insort
from collections import Counter,defaultdict,deque


def bins(lines):
    stock = Counter()
    for cmd in lines:
        op,a,*rest = cmd.split()
        if op=="SHOW":
            yield str(stock[a])
            continue
        amount = int(rest[-1])
        if op=="IN":
            stock[a]+=amount
        elif stock[a]<amount:
            yield "SHORT"
            continue
        else:
            stock[a]-=amount
        if op=="MOVE":
            b = rest[0]
            stock[b]+=amount
            yield f"{stock[a]} {stock[b]}"
        else:
            yield str(stock[a])


def draft(lines):
    previous,future = [],[]
    text = ""
    for cmd in lines:
        op,_,arg = cmd.partition(" ")
        if op=="UNDO":
            if previous:
                future.append(text)
                text = previous.pop()
        elif op=="REDO":
            if future:
                previous.append(text)
                text = future.pop()
        elif op!="SHOW":
            previous.append(text)
            future.clear()
            if op=="APPEND":
                text+=arg
            elif int(arg):
                text = text[:-int(arg)]
        assert len(text)<=300
        yield text


def tickets(lines):
    waiting = {}
    for cmd in lines:
        op,*words = cmd.split()
        if op=="OPEN":
            i,p = map(int,words)
            waiting[i] = p
            yield str(len(waiting))
        elif op=="CANCEL":
            yield "MISSING" if waiting.pop(int(words[0]),None) is None else "OK"
        elif not waiting:
            yield "NONE"
        else:
            # Dict order is insertion order. max keeps the first matching entry.
            top = max(waiting,key=waiting.get)
            if op=="NEXT":
                del waiting[top]
            yield str(top)


def meter(lines):
    history = defaultdict(deque)
    for cmd in lines:
        time,who = cmd.split()
        t,q = int(time),history[who]
        while q and t-q[0]>=10:
            q.popleft()
        if len(q)==3:
            yield "ESPERA"
        else:
            q.append(t)
            yield "SI"


def canvas(lines):
    ink = set()
    for cmd in lines:
        op,*args = cmd.split()
        if op=="SHOW":
            yield "\n".join("".join("#" if (x,y) in ink else "." for x in range(8)) for y in range(8))
            continue
        if op=="CLEAR":
            ink.clear()
        elif op=="FLIP":
            ink.symmetric_difference_update({tuple(map(int,args))})
        else:
            x,y,w,h = map(int,args)
            ink.update((x+u,y+v) for v in range(h) for u in range(w))
        yield str(len(ink))


def median(lines):
    values = []
    for cmd in lines:
        action,_,arg = cmd.partition(" ")
        if action=="ADD":
            insort(values,int(arg))
        if action=="DEL":
            ix = bisect_left(values,int(arg))
            if ix<len(values) and values[ix]==int(arg):
                values.pop(ix)
        if action=="RESET":
            values.clear()
        yield str(values[(len(values)-1)//2]) if values else "EMPTY"


def calendar(lines):
    appointments = {}
    for cmd in lines:
        action,*fields = cmd.split()
        if action=="COUNT":
            yield str(len(appointments))
        elif action=="CANCEL":
            yield "YES" if appointments.pop(int(fields[0]),None) else "NO"
        else:
            a,b = map(int,fields[-2:])
            available = all(high<=a or low>=b for low,high in appointments.values())
            if available and action=="BOOK":
                appointments[int(fields[0])] = (a,b)
            yield "YES" if available else "NO"


def lexicon(lines):
    words = set()
    for cmd in lines:
        action,arg = cmd.split()
        if action=="FIND":
            yield min((w for w in words if w.startswith(arg)),default="-")
            continue
        if action=="ADD":
            words.add(arg)
        else:
            words.discard(arg)
        yield str(len(words))


ORACLES = {f.__name__:f for f in (bins,draft,tickets,meter,canvas,median,calendar,lexicon)}
