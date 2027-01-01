"""Author a single native writer for the fused prompt-to-grayscale model and fixed USTAR layout."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from struct import pack

import compose
from compose import HERE, WRITER, MAX_INPUT, MAX_LINES, MEMBER, lanes, fit, require
from brain import BASE, ENTRY, CONST, WORK
from proof import write_new


TOKEN = WORK+MAX_INPUT+64
INPUT_END = TOKEN+16
FRAME = WORK+0x22000
MEMORY = FRAME+MAX_LINES*MEMBER+4096-WORK
NAMES, TABLE = CONST+1284, CONST+1284+4*MAX_LINES
STRIDE = 64


def digest(blob):
    return sha256(blob).hexdigest()


def constants():
    # A 512-byte POSIX header and the validated beginning of a vector program.
    empty = lanes.vector(lanes.scalar(b""))
    header = bytearray(compose.member(1,empty)[:512])
    header[148:156] = b" "*8
    data = header+empty[:772]
    require(CONST+len(data) == NAMES, "bad archive frame")
    for i in range(1,MAX_LINES+1):
        data.extend(f"{i:03}".encode()+b"\0")
    require(CONST+len(data) == TABLE, "bad member names")
    for token,bodies in compose.model().items():
        row = bytearray(STRIDE)
        row[:16] = token.encode().ljust(16,b"\0")
        if bodies:
            a,b = bodies
            require(0 < len(a.fixed) <= 8 and 0 < len(b.fixed) <= 24, "body lengths")
            row[16:21] = bytes([len(a.fixed),len(b.fixed),int(bool(a.copies)),
                                a.copies[0] if a.copies else 0,b.copies[0] if b.copies else 0])
            row[24:32] = a.fixed.ljust(8,b"\0")
            row[32:56] = b.fixed.ljust(24,b"\0")
        data.extend(row)
    require(CONST+len(data) == TABLE+32*STRIDE < WORK, "bad model")
    return bytes(data)


def instructions():
    code, labels, links = bytearray(), {}, []

    def block(label,*items):
        require(label not in labels, "duplicate label")
        labels[label] = len(code)
        for item in items:
            if isinstance(item, str):
                code.extend(bytes.fromhex(item))
            elif isinstance(item, tuple):
                opcode, target = item
                code.extend(bytes.fromhex(opcode))
                links.append((len(code),target))
                code.extend(bytes(4))
            else:
                code.extend(pack("<I",item))

    # Consume at most one byte beyond the total budget before refusing.
    block("start","be",WORK,"ba",MAX_INPUT+1)
    block("read","31ff 31c0 0f05 4885c0",("0f88","io"),("0f84","start_batch"),
          "4801c6 4829c2",("0f85","read"),("e9","reject"))
    # R11D = member index, RBP = start of this header, R12..R13 = current line.
    # R11 remains live only between the last read and the first write.
    block("start_batch","48893425",INPUT_END,"41bc",WORK,"bd",FRAME,"4531db")
    block("line","4181fb",MAX_LINES,("0f83","reject"),"4d89e5")
    block("find","4c3b2c25",INPUT_END,("0f83","found"),
          "41807d000a",("0f84","found"),"49ffc5",("e9","find"))
    block("found","4c89e8 4c29e0",("0f84","reject"),"3d",fit.LIMIT,("0f87","reject"),
          "be",CONST,"4889ef b9",1284,"f3a4 4989ff 4c8db5",1026,
          "428b049d",NAMES,"894507 4531d2")

    # Same finite text vocabulary as proof-words. R8D is the numeric argument.
    # R9 points to a fused row. R10D counts clauses. EBX marks end of line.
    block("begin","4531c0 4531c9")
    block("next","4d39ec",("0f83","last"),"31c0 31c9 48890425",TOKEN,"48890425",TOKEN+8)
    block("scan","4d39ec",("0f83","word"),"410fb60424 49ffc4",
          "3c20",("0f84","word"),"3c09",("0f84","word"),"3c0d",("0f84","word"),
          "3c30",("0f82","reject"),"3c39",("0f86","letter"),
          "0c20 3c61",("0f82","reject"),"3c7a",("0f87","reject"))
    block("letter","83f90f",("0f83","reject"),"8881",TOKEN,"ffc1",("e9","scan"))
    block("word","85c9",("0f84","next"),"488b0425",TOKEN,"488b1425",TOKEN+8,
          "3c39",("0f87","lookup"),"3c31",("0f82","reject"),
          "4585c0",("0f85","reject"),"be",TOKEN)
    block("digit","0fb606 ffc6 85c0",("0f84","next"),"83e830 83f809",("0f87","reject"),
          "456bc00a 4101c0 4181f8",255,("0f87","reject"),("e9","digit"))
    block("lookup","483d7468656e",("0f85","first"),"4885d2",("0f85","first"),
          "31db",("e9","clause"))
    block("first","bf",TABLE)
    block("search","483907",("0f85","advance"),"48395708",("0f85","advance"),
          "807f1000",("0f84","next"),"4d85c9",("0f85","reject"),"4989f9",("e9","next"))
    block("advance","4883c740 81ff",TABLE+32*STRIDE,("0f82","search"),("e9","reject"))
    block("last","bb01000000")
    block("clause","4d85c9",("0f84","reject"),"41ffc2 4183fa04",("0f87","reject"),
          "4585c0 0f95c0 413a4112",("0f85","reject"))

    # R14 and R15 are the two body cursors. Each row emits both at once.
    # A nonconstant field needs just one byte and one four-byte broadcast.
    block("tail","4c89f7 498d7118 410fb64910 f3a4 4585c0",("0f84","wide"),
          "410fb65113 45880416")
    block("wide","4989fe 4c89ff 498d7120 410fb64911 f3a4 4585c0",("0f84","done"),
          "410fb65114 4169c001010101 41890417")
    block("done","4989ff 85db",("0f84","begin"),
          "41c606c3 41c707f30f7f07 41c64704c3 4c89f8 4829e8 2d",512-5,
          "488985",512+96,"488985",512+104)

    # POSIX USTAR octal length and checksum. Each file occupies two data blocks.
    block("length","488dbd",134,"b9",11)
    block("octal","89c2 83e207 80c230 8817 48ffcf c1e803 ffc9",("0f85","octal"),
          "31c0 b9",512)
    block("sum","0fb6540dff 01d0 ffc9",("0f85","sum"),
          "66c785",154,"0020 488dbd",153,"b9",6)
    block("checksum","89c2 83e207 80c230 8817 48ffcf c1e803 ffc9",("0f85","checksum"),
          "41ffc3 81c5",MEMBER,"4d8d6501 4c3b2425",INPUT_END,("0f82","line"))
    # The untouched area following the final member supplies two zero blocks.
    block("output","be",FRAME,"8d95",1024,"29f2")
    block("write","bf01000000 b801000000 0f05 4885c0",("0f8e","io"),
          "4801c6 4829c2",("0f85","write"),"31ff",("e9","exit"))
    block("reject","bf02000000",("e9","exit"))
    block("io","bf01000000")
    block("exit","b83c000000 0f05")
    for i,target in links:
        code[i:i+4] = pack("<i",labels[target]-i-4)
    return bytes(code)


def build():
    code, data = instructions(), constants()
    n = ENTRY+len(code)
    require(n < 4096 and TOKEN+32 < FRAME and MEMORY < 1024*1024, "layout")
    ph = [(1,5,0,BASE,n,n,4096),(1,4,4096,CONST,len(data),len(data),4096),
          (1,6,0,WORK,0,MEMORY,4096),(0x6474e551,6,0,0,0,0,16)]
    head = pack("<16sHHIQQQIHHHHHH",b"\x7fELF\x02\x01\x01",2,62,1,BASE+ENTRY,64,0,0,64,56,len(ph),0,0,0)
    head += b"".join(pack("<IIQQQQQQ",kind,mode,off,addr,addr,size,mem,alignment)
                     for kind,mode,off,addr,size,mem,alignment in ph)
    return (head.ljust(ENTRY,b"\0")+code).ljust(4096,b"\0")+data


def proof(elf):
    def record(body):
        return {"constant_bytes":body.fixed.hex(),"operand_offsets":list(body.copies)}
    return {"bytes":len(elf),"machine_code":len(instructions()),"sha256":digest(elf),
            "phrases":digest(fit.TRAINING.read_bytes()),"pairs":digest(lanes.PAIRS.read_bytes()),
            "max_input":MAX_INPUT,"max_output":MEMBER*MAX_LINES+1024,"workspace":MEMORY,
            "projections":{k:[record(b) for b in v] if v else None
                           for k,v in compose.model().items()}}


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--save",type=Path,help="create an output folder")
    args = cli.parse_args()
    elf = build()
    data = (json.dumps(proof(elf), indent=2)+"\n").encode()
    if args.save:
        args.save.mkdir()
        write_new(args.save/WRITER.name,elf,executable=True)
        write_new(args.save/"model.json",data)
    else:
        require(elf == WRITER.read_bytes() and data == (HERE/"model.json").read_bytes(),
                "different batch generator")
    print(len(elf),len(instructions()),digest(elf))
