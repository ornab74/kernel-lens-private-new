# Bundled dependencies

The portable GUI contains three unmodified Python distributions.
Their original license files and metadata are preserved inside the
embedded wheels. The [builder](build.py) checks the official distribution
hashes listed in [proof_runtime.py](proof_runtime.py).

| Project | Version | License | Included notices |
|---|---|---|---|
| [CustomTkinter](https://pypi.org/project/customtkinter/5.2.2/) | 5.2.2 | MIT | `customtkinter-5.2.2.dist-info/LICENSE` |
| [darkdetect](https://pypi.org/project/darkdetect/0.8.0/) | 0.8.0 | BSD 3-Clause | `darkdetect-0.8.0.dist-info/LICENSE` |
| [packaging](https://pypi.org/project/packaging/25.0/) | 25.0 | Apache 2.0 or BSD 2-Clause | `packaging-25.0.dist-info/licenses/` |

The CustomTkinter distribution also contains the Roboto fonts by
Google under the [Apache 2.0 license](https://github.com/googlefonts/roboto/blob/main/LICENSE).
The same license text is included in the packaging wheel. The app uses
system DejaVu fonts. CPython, Tcl/Tk and Linux system libraries come
from the host.

Recover the application with `./hello-proof --recover my-project` and
inspect the wheels in `my-project/wheel/` using a ZIP reader.
