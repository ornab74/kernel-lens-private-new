"""The Proof desktop surface, shared by the emitted windows."""

import math
from pathlib import Path
import time
import tkinter as tk
from tkinter import filedialog
from tkinter.font import Font

from engine import describe, interpret
from native import Window, decode, elf, save
from proof_runtime import recover, source


PAPER, INK, MUTED, LINE = "#f7f8f6", "#162724", "#566a64", "#d9e1dc"
DARK, GREEN = "#0f2927", "#12694e"
THEMES = {
    "mint": ("#82efbf", "#173c35", "#28554a"),
    "blue": ("#89ceff", "#102d48", "#315773"),
    "violet": ("#d0b3ff", "#32274f", "#574673"),
    "coral": ("#ffa798", "#492923", "#704139"),
    "gold": ("#f6d57e", "#3c301d", "#645331"),
}
EXAMPLES = (("Message", 'Show "hello proof" in mint'),
            ("Counter", 'Make a violet counter called "Small wins"'),
            ("Clock", 'A blue clock titled "Local time"'))
SANS, MONO = "DejaVu Sans", "DejaVu Sans Mono"


class Proof:
    def __init__(self, ctk, spec, minor, bundle):
        self.ctk, self.minor, self.bundle = ctk, minor, bundle
        self.root = root = ctk.CTk()
        root.title("Proof  ·  "+spec.text)
        root.configure(fg_color=PAPER)
        root.geometry("760x570")
        root.minsize(620, 520)
        root.grid_columnconfigure(0, weight=1)
        root.grid_rowconfigure(1, weight=1)
        self.timer = None
        self.last_prompt, self.spec = "", spec
        self.dialog = None
        self.value = tk.StringVar(root, describe(spec))
        top = self.frame(root, 0, (21, 19))
        top.grid_columnconfigure(2, weight=1)
        mark = tk.Canvas(top, bg=PAPER, width=34, height=34, highlightthickness=0)
        mark.grid(row=0, column=0)
        mark.create_oval(0, 0, 33, 33, fill=DARK, outline="")
        for i, h in enumerate([6, 14, 20, 10, 4]):
            x = 9+i*4
            mark.create_line(x, 17-h/2, x, 17+h/2, width=2, fill="#96f4c5", capstyle="round")
        self.label(top, "Proof", (SANS, 22, "bold")).grid(row=0, column=1, padx=(10, 12))
        self.label(top, "Binary studio", (SANS, 14), MUTED).grid(row=0, column=2, sticky="w")
        self.source_button = self.button(top, "View source", self.view, light=True, width=122)
        self.source_button.grid(row=0, column=3, padx=(0, 9))
        self.export_button = self.button(top, "Save executable", self.export, width=163)
        self.export_button.grid(row=0, column=4)

        self.panel = ctk.CTkFrame(root, fg_color=DARK, corner_radius=20)
        self.panel.grid(row=1, column=0, padx=26, sticky="nsew")
        self.canvas = tk.Canvas(self.panel, bg=DARK, highlightthickness=0, bd=0,
                                width=450, height=165)
        self.canvas.pack(fill="both", expand=True, padx=15, pady=15)
        self.canvas.bind("<Configure>", self.draw)
        self.canvas.bind("<Button-1>", self.adjust)
        self.canvas.bind("<Motion>", self.hover)

        body = self.frame(root, 2, (17, 0))
        body.grid_columnconfigure(0, weight=1)
        self.label(body, "Prompt", (SANS, 16, "bold")).grid(row=0, column=0, sticky="w")
        self.label(body, "Runs locally", (SANS, 13), MUTED).grid(row=0, column=1, sticky="e")
        field = ctk.CTkFrame(body, fg_color="white", border_width=1,
                             border_color="#bdcec6", corner_radius=13)
        field.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(7, 11))
        field.grid_columnconfigure(0, weight=1)
        self.entry = ctk.CTkEntry(field, textvariable=self.value, font=(SANS, 15), border_width=0,
                                  height=40, fg_color="white", text_color=INK)
        self.entry.grid(row=0, column=0, padx=(11, 4), pady=7, sticky="ew")
        self.entry.bind("<Return>", lambda _: self.apply())
        self.build_button = self.button(field, "Build   ↵", self.apply, width=103)
        self.build_button.grid(row=0, column=1, padx=(0, 7), pady=7)
        bar = ctk.CTkFrame(body, fg_color="transparent")
        bar.grid(row=2, column=0, columnspan=2, sticky="ew")
        self.label(bar, "Try", (SANS, 13), MUTED).grid(row=0, column=0, padx=(0, 9))
        self.examples = []
        for i, (name, prompt) in enumerate(EXAMPLES, 1):
            btn = self.button(bar, name, lambda s=prompt: self.example(s), width=88, light=True, h=30)
            btn.grid(row=0, column=i, padx=(0, 7))
            self.examples.append(btn)
        ctk.CTkFrame(root, height=1, fg_color=LINE).grid(row=3, column=0, sticky="ew", pady=(18, 0))
        foot = self.frame(root, 4, (9, 10))
        foot.grid_columnconfigure(0, weight=1)
        self.status = self.label(foot, "", (SANS, 13), GREEN)
        self.status.grid(row=0, column=0, sticky="w")
        self.stats = self.label(foot, "", (MONO, 12), MUTED)
        self.stats.grid(row=0, column=1, sticky="e")
        self.value.trace_add("write", self.changed)
        root.bind("<Control-s>", lambda _: self.export())
        root.bind("<Control-l>", lambda _: self.focus())
        self.install(spec)

    def frame(self, parent, row, pady):
        frame = self.ctk.CTkFrame(parent, fg_color="transparent")
        frame.grid(row=row, column=0, sticky="ew", padx=26, pady=pady)
        return frame

    def label(self, parent, text, font, color=INK):
        return self.ctk.CTkLabel(parent, text=text, font=font, text_color=color)

    def button(self, parent, text, action, width, light=False, h=38):
        return self.ctk.CTkButton(parent, text=text, command=action, width=width, height=h,
                                 corner_radius=10, fg_color=PAPER if light else GREEN,
                                 text_color=INK if light else "white", border_color=LINE,
                                 border_width=1 if light else 0,
                                 hover_color="#e5eee9" if light else "#0a503d",
                                 font=(SANS, 13, "bold" if not light else "normal"))

    def focus(self):
        self.entry.focus_set()
        self.entry.select_range(0, "end")

    def changed(self, *_):
        if self.value.get() != self.last_prompt:
            self.note("Press Enter to build the new window.", color=MUTED)
        else:
            self.note("Built and verified")

    def note(self, message, color=GREEN):
        self.status.configure(text=message, text_color=color)

    def example(self, prompt):
        self.value.set(prompt)
        self.apply()

    def apply(self):
        try:
            self.install(interpret(self.value.get(), self.spec.color))
            return True
        except ValueError as e:
            self.note(str(e), "#a8352d")
            return False

    def install(self, spec):
        data = elf(spec, self.minor)+self.bundle
        recovered, minor = decode(data)
        if recovered != spec or minor != self.minor:
            raise ValueError("Could not verify the window")
        self.data, self.spec, self.count = data, recovered, 0
        self.last_prompt = self.value.get()
        self.root.title("Proof  ·  "+spec.text)
        if self.timer is not None:
            self.root.after_cancel(self.timer)
            self.timer = None
        self.note("Built and verified")
        self.stats.configure(text=f"ELF  ·  Linux x86-64  ·  {len(data)/1024:.1f} KiB")
        self.tick()

    def tick(self):
        self.draw()
        if self.spec.kind == "clock":
            self.timer = self.root.after(500, self.tick)

    def draw(self, event=None):
        c = self.canvas
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 80 or h < 80:
            return
        tint, bg, dot = THEMES[self.spec.color]
        c.configure(bg=bg)
        self.panel.configure(fg_color=bg)
        mid = w//2
        # Sparse halftone waves echo the native program bytes around the live widget.
        for side in (-1, 1):
            for col in range(min(16, int(w*.23/11))):
                x = col*11+2 if side < 0 else w-col*11-2
                y0 = h*.55+30*math.sin(col*.31+side*.8)
                for y in range(42, h-19, 11):
                    delta = abs(y-y0)
                    power = math.exp(-(delta/46)**2) * (1-col/17)
                    size = .9+1.6*power
                    c.create_oval(x-size, y-size, x+size, y+size, outline="",
                                  fill=tint if power > .72 else dot)
        c.create_oval(11, 11, 19, 19, outline="", fill=tint)
        c.create_text(29, 15, text="PREVIEW", fill=tint, font=(MONO, -12, "bold"), anchor="w")
        c.create_text(w-10, 15, text=self.spec.kind.upper(), fill="#d3dedb", font=(MONO, -12), anchor="e")
        text = self.spec.text
        font = Font(root=self.root, family=MONO, size=-46, weight="bold")
        if self.spec.kind == "message":
            size = min(52, int(h*.28))
            while size > 17:
                font.configure(size=-size)
                if font.measure(text) < w*.70:
                    break
                size -= 1
            self.heading = c.create_text(mid, h//2+4, font=font, text=text, width=int(w*.8),
                                         fill="#f5fff9", justify="center")
            left, top, right, bottom = c.bbox(self.heading)
            if bottom-top < size*1.55:
                c.create_rectangle(right+6, top+7, right+10, bottom-7, fill=tint, outline="")
        else:
            self.heading = c.create_text(mid, h*.31, text=text, width=int(w*.71), justify="center",
                                         fill="#f5fff9", font=(SANS, -17, "bold"))
            if self.spec.kind == "counter":
                for dx, name, label in ((-90, "minus", "−"), (90, "plus", "+")):
                    x, y = mid+dx, h*.64
                    c.create_oval(x-20, y-20, x+20, y+20, fill=dot, outline="", tags=name)
                    c.create_text(x, y-1, text=label, fill="white", font=(SANS, -24), tags=name)
            value = time.strftime("%H:%M:%S") if self.spec.kind == "clock" else str(self.count)
            c.create_text(mid, h*.64, text=value, fill=tint, font=(MONO, -44, "bold"))
        self.headline_font = font

    def delta(self, event):
        items = self.canvas.find_overlapping(event.x, event.y, event.x, event.y)
        tags = {key for item in items for key in self.canvas.gettags(item)}
        return int("plus" in tags)-int("minus" in tags)

    def hover(self, event):
        self.canvas.configure(cursor="hand2" if self.delta(event) else "")

    def adjust(self, event):
        self.count += self.delta(event)
        if self.spec.kind == "counter":
            self.draw()

    def ready(self):
        return self.value.get() == self.last_prompt or self.apply()

    def export(self):
        if not self.ready():
            return
        name = filedialog.asksaveasfilename(parent=self.root, title="Save Linux executable",
                                            initialfile="proof-"+self.spec.kind, confirmoverwrite=False)
        if name:
            try:
                save(name, self.data)
                self.note("Saved "+Path(name).name[:31])
            except FileExistsError:
                self.note("Choose a new filename. Existing files are kept.", "#a8352d")
            except OSError as err:
                self.note(str(err.strerror), "#a8352d")

    def view(self):
        if not self.ready():
            return
        if self.dialog and self.dialog.winfo_exists():
            self.dialog.destroy()
        ctk, data = self.ctk, self.data
        spec, minor = decode(data)
        self.dialog = win = ctk.CTkToplevel(self.root)
        win.title("Recovered source")
        win.geometry("678x415")
        win.minsize(525, 360)
        win.configure(fg_color=PAPER)
        self.label(win, "window.py", (MONO, 17, "bold")).pack(anchor="w", padx=23, pady=(17, 5))
        self.label(win, "These calls come from the ELF. The project includes the shared runtime.",
                   (SANS, 13), MUTED).pack(anchor="w", padx=23)
        code = ctk.CTkTextbox(win, font=(MONO, 13), fg_color=DARK, text_color="#e5fff2",
                              corner_radius=12, wrap="word")
        code.pack(fill="both", expand=True, padx=22, pady=(12, 0))
        code.insert("1.0", source(spec, minor))
        code.configure(state="disabled")
        note = self.label(win, "", (SANS, 12), MUTED)
        note.pack(side="left", padx=23)

        def project():
            folder = filedialog.asksaveasfilename(parent=win, title="Name a new project folder",
                                                   initialfile="proof-project", confirmoverwrite=False)
            if folder:
                try:
                    recover(folder, data)
                    note.configure(text="Saved "+Path(folder).name[:26]+"/window.py")
                except FileExistsError:
                    note.configure(text="Choose a new folder name.")
                except OSError as err:
                    note.configure(text=err.strerror)
        self.button(win, "Save project", project, width=138).pack(side="right", padx=22, pady=16)
        win.transient(self.root)

    def smoke(self):
        self.root.update()
        initial = self.spec
        actual = self.canvas.itemcget(self.heading, "text")
        if not self.root.winfo_viewable() or actual != initial.text:
            raise RuntimeError("Initial window was not visible")
        self.examples[1].invoke()
        self.root.update()
        self.canvas.event_generate("<Button-1>", x=self.canvas.winfo_width()//2+90,
                                   y=round(self.canvas.winfo_height()*.64))
        self.root.update()
        if self.count != 1 or self.spec != Window("counter", "Small wins", "violet"):
            raise RuntimeError("Counter failed")
        self.examples[2].invoke()
        self.root.update()
        if self.spec.kind != "clock" or not self.timer:
            raise RuntimeError("Clock failed")
        self.value.set('Show "hello proof" in mint')
        self.build_button.invoke()
        self.root.update()
        self.source_button.invoke()
        self.root.update()
        if not self.dialog.winfo_viewable() or decode(self.data)[0] != Window():
            raise RuntimeError("Source or build failed")
        self.root.destroy()
        return {"toolkit": self.ctk.__version__, "initial_text": actual, "visible": True,
                "clock": True, "counter": True, "build": True, "recovered_source": True}
