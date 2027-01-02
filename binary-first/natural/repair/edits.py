"""Generic local edits based on syntax and data flow. No tests, prompts or task lookup here."""
from collections import Counter
import re

from blocks import OUTPUT, RETURNS, split
from program import IDENT
from .notation import ASSIGN, NAME, STRING

READ = r"(?:line|token)\s*\(\s*\)"
TEST = re.compile(r"while\s*\(?\s*("+READ+r")\s*(!=|>|>=)\s*(-1|0)\s*\)?\s*\{")
NUMERIC = re.compile(rf"({NAME})\s*=\s*(-?[01])")
WORDS = re.compile(r"\b"+NAME+r"\b")
CONTROL = {"while","if","else","stop","invalid","break","continue","true","false"}
OPPOSITE = {"==":("!=","<",">"), "!=":("==",">=","<="), "<":("<=",">"), "<=":("<",">="),
            ">":(">=","<"), ">=":(">","<="), "||":("&&",), "&&":("||",)}
NEAR = {"0":("1","-1"), "1":("0","2"), "2":("1","3")}
SINK = re.compile(r"(print|emit|put)\s*\((.+)\)")
SEP = ('" "',r'"\t"',r'"\n"','""')


def edit(lines,i,kind,*new,span=1):
    return f"{i+2} {kind}", lines[:i]+tuple(new)+lines[i+span:]


def assignment(s):
    m = ASSIGN.fullmatch(s)
    if m and IDENT.fullmatch(m[1]):
        return m.groups()
    return None, None


def identifier(line):
    text = STRING.sub(" ",line)
    return [m[0] for m in WORDS.finditer(text)
            if m[0] not in CONTROL and not text[m.end():].lstrip().startswith(("(","["))]


def consume(xs, assigns, uses):
    """A cursor input cannot be tested twice without advancing."""
    for i,(s,t) in enumerate(zip(xs,xs[1:])):
        loop = TEST.fullmatch(s)
        dest,val = assignment(t)
        if not (loop and dest):
            continue
        read,op,n = loop.groups()
        if not ((op in ("!=",">") and n=="-1") or (op==">=" and n=="0")):
            continue
        key = read.partition("(")[0].strip()
        raw = re.sub(r"\s","",val)
        if raw==key+"()" or raw=="int("+key+"())":
            field = dest if not raw.startswith("int(") else fresh("proofitem",xs)
            rest = () if field==dest else (dest+" = int("+field+")",)
            yield edit(xs,i,"consume each item once","while true {",field+" = "+key+"()",
                       "if "+field+" == -1 {","break","}",*rest,span=2)
    # A scalar read many times but initialized only once to a small constant can be a missing input.
    for i,line in enumerate(xs):
        m = NUMERIC.fullmatch(line)
        if m and assigns[m[1]]==1 and uses[m[1]] and i<15:
            for read in ("token()","line()"):
                if any(re.search(r"\b"+read.split("(")[0]+r"\s*\(",s) for s in xs[i+1:]):
                    yield edit(xs,i,"read parameter with "+read,m[1]+" = int("+read+")")
    # Input operations in loop guards followed by a conversion can similarly skip the item.
    for i,s in enumerate(xs[:-1]):
        loop = TEST.fullmatch(s)
        if not loop:
            continue
        read = re.sub(r"\s","",loop[1])
        val = re.sub(r"\s","",xs[i+1])
        if read in val and ASSIGN.fullmatch(xs[i+1]):
            tmp = fresh("proofread",xs)
            yield edit(xs,i,"reuse guarded item","while true {",tmp+" = "+read,
                       "if "+tmp+" == -1 {","break","}",val.replace(read,tmp,1),span=2)


def fresh(prefix,lines):
    names = " ".join(lines)
    for i in range(4096):
        candidate = prefix+str(i)
        if candidate not in names:
            return candidate
    raise ValueError("no temporary")


def seams(xs):
    """Loop bounds, EOF checks, conversion, separators and local control."""
    for i,s in enumerate(xs):
        parsed = split(s)
        if parsed[0] in ("while","if","else") and parsed[-1]=="{":
            for j,word in enumerate(parsed):
                if word not in OPPOSITE:
                    continue
                if word in ("<",">","<=",">=") and j and IDENT.fullmatch(parsed[j-1]):
                    for op in ("+","-"):
                        changed = parsed[:j]+[op,"1"]+parsed[j:]
                        yield edit(xs,i,"shift comparison "+op+"1"," ".join(changed))
                for alt in OPPOSITE[word]:
                    yield edit(xs,i,"change "+word+" to "+alt," ".join(parsed[:j]+[alt]+parsed[j+1:]))
        if s in ("stop","break","continue","invalid"):
            for alt in ("break","continue","stop"):
                if alt!=s:
                    yield edit(xs,i,"change "+s+" to "+alt,alt)
        emit = SINK.fullmatch(s)
        if emit and not emit[2].startswith('"'):
            a,b = emit.groups()
            for op in ("print","emit","put"):
                if op!=a:
                    yield edit(xs,i,"write with "+op,f"{op}({b})")
        if s in ("nl()",r'emit("\n")','emit(" ")',r'emit("\t")'):
            for op in ("nl()",'emit(" ")',r'emit("\t")'):
                if s!=op:
                    yield edit(xs,i,"change output delimiter to "+op,op)
            yield edit(xs,i,"omit delimiter")
        if parsed[0] in OUTPUT and parsed[0]!="nl" and (i+1==len(xs) or xs[i+1][0] in "s}"):
            yield edit(xs,i,"terminate output line",s,"nl()")
        if any(x in parsed for x in ("part","fields")):
            for j,word in enumerate(parsed):
                if word in SEP:
                    for alt in ('""','" "',r'"\t"'):
                        if word!=alt:
                            yield edit(xs,i,"change separator to "+alt," ".join(parsed[:j]+[alt]+parsed[j+1:]))
    if any(split(s)[0] in OUTPUT for s in xs):
        yield edit(xs,0,"empty input guard","if size() == 0 {","stop","}",span=0)


def values(xs,assigns):
    """Try data-dependent alternatives, with bounded neighborhoods."""
    for i,s in enumerate(xs):
        parsed = split(s)
        dest,rhs = assignment(s)
        if dest:
            if re.fullmatch(READ,rhs) or re.fullmatch(r"part\s*\(.+\)",rhs):
                yield edit(xs,i,"parse decimal field",f"{dest} = int({rhs})")
            m = re.fullmatch(r"int\((.+)\)",rhs)
            if m:
                yield edit(xs,i,"retain text field",dest+" = "+m[1])
        for j,tok in enumerate(parsed):
            def change(replacement,label):
                return edit(xs,i,label," ".join(parsed[:j]+[replacement]+parsed[j+1:]))
            if tok in ("+","-") and j>0 and parsed[j-1] not in ("[","(","=",",","==","!="):
                yield change("-" if tok=="+" else "+","switch arithmetic sign")
            if tok in ("min","max") and j+1<len(parsed) and parsed[j+1]=="(":
                yield change("max" if tok=="min" else "min","switch extremum")
            if tok in ("line","token") and j+1<len(parsed) and parsed[j+1]=="(":
                yield change("token" if tok=="line" else "line","switch record type")
            for val in NEAR.get(tok,()):
                if j and parsed[j-1]=="-":
                    continue
                yield change(val,f"adjust {tok} to {val}")
            if tok=="[" and j+2<len(parsed) and parsed[j+2]=="]" and IDENT.fullmatch(parsed[j+1]):
                for sign in ("-","+"):
                    yield edit(xs,i,"shift single index "+sign+"1",
                               " ".join(parsed[:j+2]+[sign,"1"]+parsed[j+2:]))
        if s.endswith("{") or s=="}" or not identifier(s):
            continue
        # Replace one repeated read by a nearby *existing* variable.
        neighbors = []
        for d in (1,-1,2,-2,3,-3,0):
            if 0<=i+d<len(xs):
                for q in identifier(xs[i+d]):
                    if q in assigns and q not in neighbors:
                        neighbors.append(q)
        for j,tok in enumerate(parsed):
            if not j or tok not in assigns or j+1<len(parsed) and parsed[j+1] in ("(","["):
                continue
            for q in neighbors[:4]:
                if q!=tok:
                    yield edit(xs,i,f"use {q} instead of {tok}"," ".join(parsed[:j]+[q]+parsed[j+1:]))


def variants(xs):
    assigns,uses = Counter(),Counter()
    for s in xs:
        names = identifier(s)
        lhs,rhs = assignment(s)
        if lhs:
            assigns[lhs]+=1
            names = identifier(rhs)
        uses.update(names)
    try:
        yield from consume(xs,assigns,uses)
        yield from seams(xs)
        yield from values(xs,assigns)
    except ValueError:
        return
