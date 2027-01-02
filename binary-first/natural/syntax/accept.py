"""Read alternative spellings once. No exam data or application dispatch is available here."""
import re

from blocks import native, split
from check import generated
from dialect.translate import normalize, scalar
from program import Refusal
from repair.notation import (NAME, STRING, TOKEN, condition_assignment, complete,
                             convert_for, mutate_inplace, strip_fences, substitute)
from shared import OPS, check, sha

PRIVATE = "proof_capacity_"
TABLE = re.compile(rf"({NAME})\s*=\s*(?:array\s+of\s+size\s+(.+)|array\s*\((.+)\)|"
                   rf"\[\s*0?\s*\](?:\s*\*\s*(.+))?)")
COUNTED = re.compile(rf"for\s+{NAME}\s*(?:=|from\b)")


def normalize_once(text):
    body = TOKEN.sub(substitute,strip_fences(text))
    plain = STRING.sub(" ",body)
    check(PRIVATE not in plain,"reserved variable name")
    lines,used,changes = [],set(),[]
    depth = 0
    for i,line in enumerate(convert_for(body)):
        check(len(line)<=2048,"statement too long")
        stmt = re.sub(r"^(?:var|let|long|int|bool|string)\s+(?=[A-Za-z_])","",line)
        declaration = TABLE.fullmatch(stmt)
        if declaration:
            name,*bounds = declaration.groups()
            check(depth==0 and name not in used and re.search(r"\b"+name+r"\s*\[",plain),
                  "only initial top-level table declarations")
            length = next((n for n in bounds if n is not None),None)
            if length is not None:
                capacity = PRIVATE+str(i)
                lines.extend([f"{capacity} = {scalar(split(length))}",
                              f"if {capacity} < 0 || {capacity} > 2097152 {{","invalid","}"])
            changes.append("implicit zeroed table")
        else:
            step = mutate_inplace(stmt)
            step = "stop" if step in ("return","return 0") else step
            parts = condition_assignment(step)
            lines.extend(parts)
            depth += int(stmt.endswith("{"))-int(stmt=="}")
        used.update(re.findall(NAME,STRING.sub(" ",stmt)))
        check(0<=depth<=48 and len(lines)<=2*OPS,"excessive expansion")
    check(not depth and lines,"incomplete program")
    result = complete(lines)
    if any(COUNTED.match(s) for s in lines):
        result,loops = normalize(result)
        changes.extend(loops)
    return result,changes


def inspect(text):
    """Return a decision and proposed bytes, without running any candidate."""
    check(isinstance(text,str) and len(text.encode())<=48000, "invalid answer length")
    info = dict(original=sha(text.encode()))
    try:
        _,raw = generated(native(text))
    except Refusal as exc:
        return dict(info,decision=str(exc)),None
    except (ValueError,OverflowError) as exc:
        info["rejected"] = str(exc)[:300]
    else:
        return dict(info,decision="ORIGINAL",image=sha(raw)),raw
    try:
        converted,notes = normalize_once(text)
        _,raw = generated(native(converted))
    except (ValueError,OverflowError) as exc:
        return dict(info,decision="FORMAT",failure=str(exc)[:300]),None
    return dict(info,decision="TRANSLATED",image=sha(raw),text=converted,changes=notes),raw
