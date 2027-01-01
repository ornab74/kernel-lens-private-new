"""Runtime shared by all Proof windows. Each native method call binds one widget."""

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from zipfile import ZipFile, ZipInfo

from engine import interpret
from native import PREFIX, Window, decode, elf, save


WHEELS = {
    "customtkinter-5.2.2-py3-none-any.whl":
        "14ad3e7cd3cb3b9eb642b9d4e8711ae80d3f79fb82545ad11258eeffb2e6b37c",
    "darkdetect-0.8.0-py3-none-any.whl":
        "a7509ccf517eaad92b31c214f593dbcf138ea8a43b2935406bbd565e15527a85",
    "packaging-25.0-py3-none-any.whl":
        "29572ef2b1f17581046b3a2227d5c611fb25ec70ca1ba8554b24b0e69331a484",
}
MODULES = ("native.py", "engine.py", "proof_runtime.py", "desktop.py", "__main__.py")
HOME = Path(__file__).parent
PROGRAM = []


def palette(color):
    PROGRAM.append(("palette", color))


def message(text):
    PROGRAM.append(("message", text))


def clock(text):
    PROGRAM.append(("clock", text))


def counter(text):
    PROGRAM.append(("counter", text))


def composer(mode):
    PROGRAM.append(("composer", mode))


def checked_wheel(name, data):
    if hashlib.sha256(data).hexdigest() != WHEELS[name]:
        raise ValueError("Incorrect dependency "+name)
    return data


def payload(root, wheels):
    """Byte-stable ZIP shared by every native image, independent of the prompt."""
    out = io.BytesIO()
    with ZipFile(out, "w") as bundle:
        for name in MODULES:
            bundle.writestr(ZipInfo(name), (root/name).read_bytes())
        for name in WHEELS:
            bundle.writestr(ZipInfo("wheel/"+name), checked_wheel(name, (wheels/name).read_bytes()))
    return out.getvalue()


def source(spec, version):
    """Produce editable calls from the decoded method operands."""
    methods = [k for k, _ in spec.calls()]
    lines = ['"""A Proof window recovered from the native widget calls."""',
             "", "from proof_runtime import "+", ".join([*methods, "finish"]), "",
             "", 'if __name__ == "__main__":']
    lines.extend(f"    {name}({value!r})" for name, value in spec.calls())
    lines.append(f"    raise SystemExit(finish(version={version}))")
    return "\n".join(lines)+"\n"


def recover(folder, data):
    """Recover one editable application and the unchanged runtime it uses."""
    spec, version = decode(data)
    with ZipFile(io.BytesIO(data[PREFIX:])) as archive:
        entries = {name: archive.read(name) for name in MODULES}
        entries.update({"wheel/"+w: checked_wheel(w, archive.read("wheel/"+w)) for w in WHEELS})
    folder = Path(folder).expanduser()
    folder.mkdir(mode=0o755)
    (folder/"wheel").mkdir()
    for name, content in entries.items():
        (folder/name).write_bytes(content)
    (folder/"window.py").write_text(source(spec, version), encoding="utf-8")


def load_ui(bundle, scratch):
    # The toolkit opens theme JSON files by path. Unpack only pinned resources.
    with ZipFile(io.BytesIO(bundle)) as archive:
        for name in WHEELS:
            raw = checked_wheel(name, archive.read("wheel/"+name))
            with ZipFile(io.BytesIO(raw)) as wheel:
                wheel.extractall(scratch)
    sys.path.insert(0, str(scratch))
    # CustomTkinter 5.2.2 installs fonts during import. Keep those in temporary storage.
    home = os.environ.get("HOME")
    try:
        os.environ["HOME"] = str(scratch)
        import customtkinter as ctk
        from customtkinter.windows.widgets.core_rendering import DrawEngine
        DrawEngine.preferred_drawing_method = "circle_shapes"
    finally:
        if home is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = home
    ctk.set_appearance_mode("light")
    return ctk


def options(argv):
    parser = argparse.ArgumentParser(prog="hello-proof",
        description="Generate a CustomTkinter window and export a Linux x86-64 executable.")
    parser.add_argument("--prompt", metavar="TEXT", help='try: Show "hello proof" in mint')
    parser.add_argument("--python", type=int, choices=(10, 11, 12, 13), metavar="MINOR",
                        help="target libpython3.MINOR when exporting (10 to 13)")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--output", type=Path, metavar="NEW_FILE", help="write an executable and exit")
    actions.add_argument("--inspect", action="store_true", help="describe the generated program")
    actions.add_argument("--source", action="store_true", help="print the recovered application source")
    actions.add_argument("--recover", type=Path, metavar="NEW_DIR", help="export the editable project")
    actions.add_argument("--smoke-test", action="store_true", help="exercise widgets on a display and exit")
    return parser.parse_args(argv)


def report(data):
    spec, version = decode(data)
    return {"target": "Linux x86-64", "python": "3."+str(version),
            "calls": spec.calls(), "bytes": len(data), "native_prefix_bytes": PREFIX,
            "sha256": hashlib.sha256(data).hexdigest(),
            "runtime_sha256": hashlib.sha256(data[PREFIX:]).hexdigest()}


def run(spec, version, bundle, argv):
    try:
        args = options(argv)
    except SystemExit as e:
        return int(e.code)
    if args.prompt is not None:
        spec = interpret(args.prompt, spec.color)
    version = args.python or version
    data = elf(spec, version)+bundle
    recovered, minor = decode(data)
    if args.source:
        print(source(recovered, minor), end="")
    elif args.inspect:
        print(json.dumps(report(data), indent=2, ensure_ascii=False))
    elif args.recover:
        recover(args.recover, data)
        print("Recovered", args.recover/"window.py")
    elif args.output:
        save(args.output, data)
        print(args.output, len(data), "bytes", report(data)["sha256"])
    else:
        with tempfile.TemporaryDirectory(prefix="hello-proof-") as tmp:
            import tkinter
            import desktop
            # The renderer can run in a read-only home directory.
            os.environ["XDG_CACHE_HOME"] = tmp
            ctk = load_ui(bundle, Path(tmp))
            try:
                app = desktop.Proof(ctk, recovered, minor, bundle)
            except tkinter.TclError as e:
                print(f"Cannot open the Tk display ({e}). Use --inspect or --output without a display.",
                      file=sys.stderr)
                return 1
            if args.smoke_test:
                print(json.dumps(app.smoke(), ensure_ascii=False))
            else:
                app.root.mainloop()
    return 0


def finish(version=None):
    try:
        if len(PROGRAM) != 3:
            raise ValueError("Expected three native widget calls")
        spec = Window(*PROGRAM[1], PROGRAM[0][1])
        if tuple(PROGRAM) != spec.calls():
            raise ValueError("Invalid widget sequence")
        if version is None:
            # The Linux ELF entered this function via the embedded CPython runtime.
            data = Path("/proc/self/exe").read_bytes()
            decoded, version = decode(data)
            if decoded != spec:
                raise ValueError("Native calls differ from recovered program")
            sys.argv = [os.fsdecode(v) for v in Path("/proc/self/cmdline").read_bytes().split(b"\0")[:-1]]
            bundle = data[PREFIX:]
        else:
            bundle = payload(HOME, HOME/"wheel")
        return run(spec, version, bundle, sys.argv[1:])
    except (ValueError, OSError, ImportError) as err:
        print(f"Proof could not finish. {err}", file=sys.stderr)
        return 2
