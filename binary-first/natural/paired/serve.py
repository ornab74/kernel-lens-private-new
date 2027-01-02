"""Verify and launch the archived 4B Linux backend on a local Unix socket."""
from argparse import ArgumentParser
import os
from pathlib import Path
import subprocess
import tarfile
from tempfile import TemporaryDirectory

from backup.pack import SOURCES
from model import PROGRAM, verify
from shared import check

MODEL = "q4.gguf"
RUNTIME = "llama.tar.gz"
ALIAS = "qwen4"
SERVER = ("--alias qwen4 --offline --no-ui --no-slots --reasoning off "
          "--ctx-size 32768 --parallel 4 -t 4 -tb 4 -fa on --cache-ram 0").split()


def validate(directory):
    check(directory.is_dir() and directory.stat().st_uid==os.getuid()
          and directory.stat().st_mode & 0o077 == 0, "use a private directory owned by your user")
    for f in (MODEL,RUNTIME):
        verify(directory/f,SOURCES[f][2])


def serve(directory):
    endpoint = directory/"proof-4b.sock"
    check(len(os.fsencode(endpoint))<=100,"use a shorter model directory")
    check(not os.path.lexists(endpoint),"socket path already exists")
    validate(directory)
    with TemporaryDirectory(dir=directory) as tmp:
        with tarfile.open(directory/RUNTIME) as archive:
            archive.extractall(tmp,filter="data")
        program = Path(tmp)/"llama-b13895"/"llama-server"
        verify(program,PROGRAM)
        print("Launching",ALIAS,endpoint,flush=True)
        child = subprocess.Popen([program,"-m",directory/MODEL,"--host",endpoint,*SERVER])
        try:
            return child.wait()
        except KeyboardInterrupt:
            child.terminate()
            return child.wait()
        finally:
            if endpoint.is_socket():
                endpoint.unlink()


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path,help="private directory with q4.gguf and llama.tar.gz")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        raise SystemExit(serve(args.directory.expanduser().resolve()))
    except (OSError,ValueError,tarfile.TarError) as error:
        parser.error(str(error))
