"""Translate a narrow counted-loop dialect into already supported bounded operations."""
from dataclasses import dataclass
import re

from blocks import QUOTED,proposal,split,statements
from program import IDENT
from repair.notation import NAME,TOKEN,complete,mutate_inplace,strip_fences,substitute
from shared import OPS,check

ARRAY = re.compile(rf"({NAME})\s*=\s*array\s+of\s+size\s+(.+)")
NO_STRINGS = re.compile(QUOTED)
PRIVATE = "proof_counted_"


@dataclass
class Loop:
    name: str
    limit: str
    up: bool

    def advance(self):
        op = "+" if self.up else "-"
        # Do not increment through a signed endpoint. A continue takes this same path.
        return [f"if {self.name} == {self.limit} {{","break","}",f"{self.name} = {self.name} {op} 1"]


def scalar(tokens):
    check(0<len(tokens)<=64,"bound size")
    for i,t in enumerate(tokens):
        check(IDENT.fullmatch(t) or t.isdecimal() or t in ("+","-","*","/","%","(",")"),"non-scalar bound")
        if t=="(" and i:
            check(not IDENT.fullmatch(tokens[i-1]),"calls are unavailable in bounds")
    return " ".join(tokens)


def expand(line,serial,stack):
    words = split(line)
    check(len(words)>=7 and words[2] in ("=","from") and words[-1]=="{","expected a counted loop")
    separators = [i for i,x in enumerate(words) if x in ("to","downto")]
    check(len(separators)==1,"one to or downto required")
    index = words[1]
    check(IDENT.fullmatch(index) and not any(isinstance(q,Loop) and q.name==index for q in stack),
          "new loop index required")
    pivot = separators[0]
    lo,hi = scalar(words[3:pivot]),scalar(words[pivot+1:-1])
    start,limit = PRIVATE+str(serial)+"_from",PRIVATE+str(serial)+"_end"
    desc = Loop(index,limit,words[pivot]=="to")
    direction = "<=" if desc.up else ">="
    # Snapshot both bounds before writing the loop variable. Bounds never read the input.
    return desc,[f"{start} = {lo}",f"{limit} = {hi}",f"{index} = {start}",
                 f"while {index} {direction} {limit} {{"]


def normalize(answer):
    """Process only complete model outputs. Validate the translated program without executing it."""
    body = TOKEN.sub(substitute,strip_fences(answer))
    code = NO_STRINGS.sub(" ",body)
    check(PRIVATE not in code,"reserved name")
    result,stack,changes = [],[],[]
    used = set()
    for i,original in enumerate(statements(body)):
        line = mutate_inplace(original)
        plain = NO_STRINGS.sub(" ",line)
        match = ARRAY.fullmatch(plain)
        if match:
            name = match[1]
            check(not stack and name not in used and re.search(r"\b"+name+r"\s*\[",code),
                  "expected a first, top-level array declaration")
            size = scalar(split(match[2]))
            n = PRIVATE+str(i)+"_size"
            result.extend((f"{n} = {size}",f"if {n} < 0 || {n} > 2097152 {{","invalid","}"))
            changes.append("check array size")
        elif re.match(r"for\b",line):
            loop,header = expand(line,i,stack)
            stack.append(loop)
            result.extend(header)
            changes.append("inclusive loop")
        elif line=="continue":
            owner = next((v for v in reversed(stack) if v is not None),None)
            if isinstance(owner,Loop):
                result.extend(owner.advance())
            result.append(line)
        elif line=="}":
            check(stack,"unexpected closing brace")
            end = stack.pop()
            if isinstance(end,Loop):
                result.extend(end.advance())
            result.append(line)
        elif line.endswith("{"):
            stack.append(False if re.match(r"while\b",line) else None)
            result.append(line)
        else:
            assignment = re.match(rf"({NAME})\s*=(?!=)",plain)
            if assignment:
                check(not any(isinstance(j,Loop) and j.name==assignment[1] for j in stack),"loop index assignment")
            result.append(line)
        used.update(re.findall(NAME,plain))
        check(len(result)<=2*OPS and len(stack)<=48,"expanded program too large")
    check(not stack,"incomplete loop")
    check("inclusive loop" in changes,"no supported counted loop")
    final = complete(result)
    proposal(final)
    return final,changes
