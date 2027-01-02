"""Select the ABI once in a dedicated Python process before importing any writer or reader."""
from pathlib import Path
import sys
import json
import shared

HERE = Path(__file__).resolve().parent
BASE = HERE.parent


def select():
    # The original study modules are frozen. Both targets can use those identical modules by
    # selecting their resource root before import. Never rebind a reader or a process in use.
    shared.check(shared.ROOT==BASE,"target already set")
    shared.check(not any(m in sys.modules for m in ("elf","reader","direct","recover","check","readable")),
                 "run the interactive target as a separate Python process")
    info = json.loads((HERE/"transfer.json").read_bytes())
    shared.check(not info["changed_factors"] and not info["entry_changed"],"different predictor")
    for resource,path in (("live",HERE/"intervals.json"),("batch",BASE/"intervals.json"),
                          ("abi",HERE/"lib/abi.json"),("library",HERE/"lib/service.bin"),
                          ("source",HERE/"lib/runtime.c")):
        shared.check(shared.filehash(path)==info[resource],"changed interactive resource")
    a,b = [json.loads((base/"intervals.json").read_bytes()) for base in (BASE,HERE)]
    shared.check(a.pop("abi")==shared.filehash(BASE/"lib/abi.json")
                 and b.pop("abi")==info["abi"] and a==b,"byte weights differ")
    shared.ROOT = HERE


def active():
    shared.check(shared.ROOT==HERE,"interactive ABI is not active")
