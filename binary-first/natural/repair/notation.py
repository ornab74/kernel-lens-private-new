"""Normalize common notations into the existing bounded grammar. Never evaluate input text."""
import json
import re

from blocks import QUOTED, split, statements
from program import IDENT
from shared import OPS, check

NAME = r"[A-Za-z_][A-Za-z_0-9]{0,62}"
STRING = re.compile(QUOTED)
TOKEN = re.compile(QUOTED + r"""|'(?:[^'\\\n]|\\.)*'|//[^\n]*|\#[^\n]*|\b(?:and|or|not|True|False|elif)\b""")
NORMAL = {"and":"&&","or":"||","not":"!","True":"true","False":"false","elif":"else if"}
ASSIGN = re.compile(rf"({NAME}(?:\s*\[.+\])?)\s*=(?!=)\s*(.+)")
BRACKET = re.compile(rf"({NAME})\s*=\s*\[\s*0?\s*\](?:\s*\*\s*(?:{NAME}|\d+))?")
INPLACE = re.compile(rf"({NAME}(?:\s*\[.+\])?)\s*([+\-*/%&|^])=\s*(.+)")
INC = re.compile(rf"({NAME}(?:\s*\[.+\])?)\s*(\+\+|--)")
REPEAT = re.compile(r"for\s*\(([^;{}\n]+);([^;{}\n]+);([^;{}\n]+)\)\s*\{")
RANGE = re.compile(rf"for\s+({NAME})\s+in\s+range\(([^()]+)\)\s*\{{")


def strip_fences(text):
    check(isinstance(text,str) and len(text.encode()) <= 48000, "response length")
    lines = [s.strip() for s in text.splitlines() if s.strip()]
    if lines and lines[0].startswith("```") and lines[-1]=="```":
        lines = lines[1:-1]
    check(3<=len(lines)<=2*OPS and lines[0]=="PROGRAM" and lines[-1]=="END", "incomplete answer")
    return "\n".join(lines[1:-1])


def substitute(match):
    token = match[0]
    if token.startswith(("#","//")):
        return ""
    if token.startswith("'"):
        # Only JSON escapes and an escaped single quote. Arbitrary language expressions are rejected.
        value = token[1:-1].replace("\\'","'").replace('"','\\"')
        return json.dumps(json.loads('"'+value+'"'))
    return NORMAL.get(token,token)


def mutate_inplace(s):
    match = INC.fullmatch(s)
    if match:
        a, op = match.groups()
        return f"{a} = {a} {op[0]} 1"
    match = INPLACE.fullmatch(s)
    if match:
        a, op, rhs = match.groups()
        return f"{a} = {a} {op} ({rhs})"
    return s


def convert_for(body):
    """Reduce C-style and range loops with explicit continue behavior."""
    for_calls = {}
    def protect(match):
        if match[0].startswith('"'):
            return match[0]
        label = "proofForInternal"+str(len(for_calls))
        check(label not in body,"reserved loop name")
        for_calls[label] = [m.strip() for m in match.groups()]
        return "\n"+label+" {\n"

    masked = re.compile(QUOTED+"|"+REPEAT.pattern).sub(protect,body)
    result, stack = [], []
    for s in statements(masked):
        if s=="continue":
            update = next((step for step in reversed(stack) if step is not None),"")
            if update:
                result.append(update)
        if s=="}":
            check(stack,"unmatched block")
            step = stack.pop()
            if step:
                result.append(step)
        elif s.endswith("{"):
            key = s[:-1].strip()
            if key in for_calls:
                init,cond,inc = for_calls[key]
                result.extend((init,"while "+cond+" {"))
                stack.append(mutate_inplace(inc))
                continue
            m = RANGE.fullmatch(s)
            if m:
                var,args = m.groups()
                bounds = [v.strip() for v in args.split(",")]
                check(len(bounds) in (1,2,3),"range arity")
                if len(bounds)==1:
                    bounds.insert(0,"0")
                step = int(bounds[2]) if len(bounds)==3 else 1
                check(step, "zero step")
                op = "<" if step>0 else ">"
                result.extend((f"{var} = {bounds[0]}",f"while {var} {op} {bounds[1]} {{"))
                stack.append(f"{var} = {var} + {step}")
                continue
            stack.append("" if re.match(r"while\b",s) else None)
        result.append(s)
    check(not stack,"unclosed block")
    return result


def condition_assignment(line):
    """Handle top-level conditional expressions only."""
    m = ASSIGN.fullmatch(line)
    if not m:
        return [line]
    dest,value = m.groups()
    punctuation = STRING.sub(lambda s:" "*len(s[0]),value)
    if punctuation.count("?")==1 and punctuation.count(":")==1:
        q,c = punctuation.index("?"),punctuation.index(":")
        check(0<q<c,"ternary order")
        cond,yes,no = value[:q], value[q+1:c],value[c+1:]
    else:
        parts = split(value)
        while len(parts)>2 and parts[0]=="(" and parts[-1]==")":
            depth = 0
            for i,t in enumerate(parts):
                depth += (t=="(")-(t==")")
                if not depth:
                    break
            if i!=len(parts)-1:
                break
            parts = parts[1:-1]
        if not any(p in ("==","<",">","<=",">=","!=","&&","||") for p in parts):
            return [line]
        cond,yes,no = value,"1","0"
    return ["if "+cond.strip()+" {",dest+" = "+yes.strip(),"}","else {",dest+" = "+no.strip(),"}"]


def clean(body):
    body = TOKEN.sub(substitute,body)
    lines, arrays = [], set()
    for s in convert_for(body):
        s = re.sub(r"^(?:var|let|long|int|bool|string)\s+(?=[A-Za-z_])","",s)
        m = BRACKET.fullmatch(s)
        if m:
            # Arrays have implicit zero initialization. Only omit a declaration if used as an array.
            check(m[1] not in arrays and re.search(r"\b"+m[1]+r"\s*\[",body),"array initializer")
            arrays.add(m[1])
            continue
        s = mutate_inplace(s)
        if s=="return" or s=="return 0":
            s = "stop"
        m = re.fullmatch(r"put\s*\(\s*("+QUOTED+r")\s*\)",s)
        if m:
            s = "emit("+m[1]+")"
        lines.extend(condition_assignment(s))
    check(0<len(lines)<=2*OPS, "empty or long body")
    return tuple(lines)


def roots(text):
    """Try the intact body first. Do not convert clarifications or incomplete answers."""
    try:
        body = strip_fences(text)
        yield "as written", tuple(statements(body))
    except ValueError:
        return
    try:
        yield "normalize notation", clean(body)
    except (ValueError,OverflowError):
        pass


def complete(lines):
    return "\n".join(("PROGRAM",*lines,"END",""))
