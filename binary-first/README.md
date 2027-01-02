# Proof

**[Free-form Linux requests](natural)** · **[4B and 9B backups](natural/backup)** · **[Full model index](../model-archive)**

**[Try the Linux application writer](apps/README.md)** · **[Offline studio](apps/Studio.html)** · **[Benchmarks](apps/RESULTS.md)** · **[Reproduce](apps/REPRODUCE.md)**

The structured writers generate standalone Linux x86-64 search, sort,
HTTP, PNG and table programs plus a classic BPF filter for one local
socket. A separate reader checks the files and produces equivalent C.
Start with `cd binary-first/apps` from the repository root and run
`sh demo.sh`. The [current table predictor](apps/table/README.md)
supports six output modes. The [confined batch writer](apps/bulk/README.md)
emits up to 256 Linux programs at once. A [minimal guest test](apps/boot/README.md)
starts with the trained writers and a supervisor and checks the files
and outputs produced inside Linux. The original desktop and neural
experiments follow.

**[Twenty ways to write a program before its source exists](INNOVATIONS.md)**
· **[Get the small checkout](CHECKOUT.md)**
· **[Compare creation and execution times](lab/SPEED.md)**
· **[Learn a 16-pixel vector program from paired binaries](lanes/README.md)**
· **[Create 256 independent programs in a single call](batch/README.md)** · **[See the measured throughput](batch/README.md#what-gets-faster)**
· **[Check all 256 before executing any of them](check/README.md)**
· **[Turn a short text prompt into a Linux program](words/README.md)**
· **[Edit a prompt and its bits offline](studio/Word-Writer.html)**
· **[Run the standalone neural writer](lab/README.md)**
· **[Explore individual predicted bits](studio/Bit-Writer.html)**
· **[Draw a curve and export an ELF](studio/README.md)**
· **[Learn a stateful line reader](streams/README.md)**

The desktop app below tests prompts and source recovery. The
[native experiment](lab/README.md) goes further. Its generator and
its output are both Linux executables that can run without Python,
an assembler, a linker or a compiler.

## Choose a starting point

| Your input | Start here | Output |
|---|---|---|
| `halve the brightness then add 37 then invert` | [Word Writer](studio/Word-Writer.html) or `cd words && sh demo.sh` | 525-byte Linux filter with a readable C function |
| A scalar filter from Word Writer or the exact curve writer | [Vector walkthrough](lanes/README.md) or `cd lanes && sh demo.sh` | Native 16-pixel program, scalar tail and optional C readback |
| One request per line | [Batch writer](batch/README.md) or `cd batch && sh demo.sh` | A tar archive with up to 256 runnable programs |
| Expected curves and a batch archive | [Standalone checker](check/README.md) or `cd check && sh demo.sh` | A comparison of the scalar and packed code with every requested value |
| A requested value for every shade of gray | [Bit Writer](studio/Bit-Writer.html) or `cd lab && sh demo.sh` | Neural attempt, exact search and a table alternative |
| A curve drawn by hand | [Proof Studio](studio/Proof-Studio.html) | Linux filters for x86-64, ARM64 and RISC-V 64 |
| A stream of text examples | [Learned state transitions](streams/README.md) | Three native text filters with C readback |
| A request for a window | [Desktop walkthrough](#run-it) | A native entry point to a packaged CustomTkinter app |

On GitHub, use **Download raw file** to save a browser demo. Open the
saved HTML locally. All three work offline. For the shell demos, start
from this directory in a trusted writable checkout on x86-64 Linux.

![The generated CustomTkinter window displaying hello proof](hello-proof.png)

[Download the Linux x86-64 executable](hello-proof) · [Open the native writer](native.py) · [Read the prompt model](engine.py)

The first output of this experiment is a program you can run. It displays
**hello proof**, accepts a short prompt, generates a new native program in
memory and decodes that program to update the preview. **Save executable**
writes a separate ELF file. **View source** reads back the native
calls and lets you save an editable Python project.

## Run it

Use a graphical Linux session. The native executable targets x86-64,
glibc, `libpython3.13.so.1.0` and Python 3.13 with Tk. On Debian 13 the
relevant packages are `libpython3.13` and `python3-tk`. The executable
includes CustomTkinter 5.2.2, darkdetect 0.8.0 and packaging 25.0.
Use a trusted copy and compare its SHA-256 with [the checksum](SHA256SUMS).

```sh
cd binary-first
sha256sum -c SHA256SUMS
chmod +x hello-proof
./hello-proof
```

For a different Python installation, the same file doubles as a Python
zip application. Run `python3 -I hello-proof` with Python 3.10 or later
and Tk. This fallback interprets the decoded widget calls. For a native
build targeting a different supported CPython library, use for example
`python3 -I hello-proof --python 12 --output proof-312`.

Try these prompts. Use quotes to keep the words inside a message literal.

- `Show "hello proof" in mint`
- `A violet counter called "Small wins"`
- `A blue clock titled "Local time"`

Press Enter or **Build**. The counter has plus and minus controls.
Ctrl+L selects the prompt. Ctrl+S exports the current window. Output
files and recovered project folders must have new names. No cloud model,
API key, compiler, link editor or network is required to create a variant.

## Verify the binary-to-source round trip

```sh
./hello-proof --inspect
./hello-proof --prompt 'A blue clock titled "Local time"' --output my-clock
./my-clock --source
./my-clock --recover my-project
python3 my-project/window.py --output second-clock
cmp my-clock second-clock
./my-clock --smoke-test
```

Only the last command needs a display. It opens the window, reads the
actual text on screen, exercises the counter, clock and Build controls,
opens the source view and exits. To edit a recovered project, change
the calls in `window.py`. The three widget functions are `message`,
`counter` and `clock`. Run `python3 my-project/window.py` to preview it.

## What is native

An LLM wrote the x86-64 instruction encodings, ABI setup, ELF layout,
relocations, inverse decoder and desktop runtime for this experiment.
The local prompt engine learns two small text classifiers from 64
illustrative phrases. It picks a widget and color. The quoted words
travel separately as data. Unknown requests can be misclassified.
This is a deliberately small language for generating windows.

The [writer](native.py) emits a position-independent ELF with separate
read-only data, executable code and writable imports. The native program
initializes isolated CPython and issues three widget calls in its
150-byte `.proofui` section. Each instruction sequence loads the
method and literal addresses relative to the instruction pointer. The
decoder reads those operands and requires exact re-encoding of the
16 KiB native prefix. Inspect it with the following commands.

```sh
readelf -lW hello-proof
objdump -d -j .proofui hello-proof
```

An identical appended ZIP supplies the shared runtime and dependencies
for all variants. CustomTkinter uses its regular Python and Tk rendering
stack. CPython can translate the shared Python modules to bytecode at
startup. The native GUI program skips a per-window source build. The
runtime, libraries and operating system were built previously. Recognition
of the native prefix does not authenticate the ZIP or validate untrusted
files. Recovery is limited to this exact vocabulary. It reconstructs
the application calls and copies the packaged runtime.

## Reproduce

The [complete replay record](verification/README.md) includes the
command, tested commit and console output from a fresh GitHub checkout.

To check all three browser bundles, the writer files, model records,
stream certificates, desktop package and local tests together, run
`python3 -B replay.py` from here. The quick check uses the wheels
already in the desktop package. It expects x86-64 Linux, Python 3.11
or newer, NumPy and executable temporary storage. Some tests use GCC
for independent comparison. See [lab requirements](lab/README.md) and
[browser requirements](studio/README.md).

| Additional option | What it checks |
|---|---|
| `--history` | The order of experiments and published evidence in a full Git clone |
| `--gui` | Native desktop, portable entry point and Tk controls with a display |
| `--browser` | Controls and saved files in offline Chromium through Playwright |
| `--full` | Full native process replays on x86-64 and full browser comparisons if requested |
| `--ports` | ARM64 and RISC-V through QEMU user-mode emulation |
| `--logs` | The two serial log studies in the full repository |

The next two commands specifically reproduce the desktop app.

```sh
python3 -B build.py hello-proof --verify
python3 -B -m unittest test_proof -v
```

The builder downloads three pinned wheels from PyPI and verifies each
SHA-256 before use. For offline reproduction, give it `--wheels my-project/wheel`
after recovering the project above. The wheels include upstream license
files in their `.dist-info` directories. [Dependency notices](NOTICE.md)
identify the projects and versions. Desktop tests require a display.
The native launch test requires the target runtime.
