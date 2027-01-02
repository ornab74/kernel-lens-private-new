"""Replay development tasks and try fresh solutions on the local server."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json

from local import sample
from session import screen
from shared import encode, save

HERE = Path(__file__).resolve().parent
tasks={
'num':[(b"7 -9 31 2\n",(0,b"31,-9,31\n")),(b"",(0,b"EMPTY\n")),(b"0",(0,b"0,0,0\n")),(b"-8 -2 -9\n",(0,b"-19,-9,-2\n"))],
'channel':[(b"red\t20\nblue\t0\nred\t-2\ngarbage\n",(0,b"red\t18\nblue\t0\n")),(b"",(0,b"")),(b"a\ta\n\t5\nQ\t-4\nb\t1\t3\nQ\t8",(0,b"Q\t4\n"))],
'paren':[(b"(a)\n()()\n(()\n)(\n\n",(0,b"OK\nOK\nBAD\nBAD\nOK\n")),(b"",(0,b"")),(b")(\n(\n)\n()\n0",(0,b"BAD\nBAD\nBAD\nOK\nOK\n"))]}


def trial(i, directory, socket):
    prompt = json.loads((HERE/f"e{i}.json").read_bytes())["request"]
    result = sample(prompt, socket)
    save(directory/f"long{i}.json", encode(result))
    examples = list(tasks.values())[i-1]
    verdict, _ = screen(result["text"], examples)
    print(i, result["usage"]["completion_tokens"], verdict["status"], verdict.get("message"),
          [r["ok"] for r in verdict["visible"]], flush=True)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("socket", type=Path)
    cli.add_argument("directory", type=Path)
    args = cli.parse_args()
    with ThreadPoolExecutor(3) as pool:
        jobs = [pool.submit(trial, i, args.directory, args.socket) for i in range(1,4)]
        for task in jobs:
            task.result()
