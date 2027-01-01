const el = id => document.getElementById(id);
const set = (id, text) => { el(id).textContent = text; };
const arch = el("arch"), chart = el("curve"), preview = el("sample");
const controls = ["input", "expected", "download", "save-c"];
function enable(on) {
  for (const id of controls) el(id).disabled = !on;
}
function fail(err) {
  enable(false);
  el("error").hidden = false;
  set("error", "Export stopped. Use a recent browser and the original HTML file. " + err.message);
}

async function studio() {
  const engine = proofEngine(data);
  const channel = new Blob([engine.decode(data.sample)]).stream().pipeThrough(new DecompressionStream("deflate"));
  const input = new Uint8Array(await new Response(channel).arrayBuffer());
  const ctx = preview.getContext("2d");
  const frame = ctx.createImageData(preview.width, preview.height);
  if (input.length * 4 !== frame.data.length) throw Error("Unexpected sample size.");
  const recipe = (...names) => engine.response(names.map(n => engine.ops.findIndex(op => op.name === n)));
  const flat = recipe();
  const choices = {
    "High contrast": recipe("minus32", "double", "clear2", "minus4"),
    "Soft light": recipe("half", "plus64"),
    "Negative": recipe("invert"),
    "Posterize": recipe("clear6", "fill4"),
    "Solarize": flat.map(i => 2 * Math.min(i, 255-i))
  };
  let y = flat.slice(), cursor = 128, mark = false, drag = null, queued = false;
  let program, name, showInput = false;
  const buttons = [];

  function picture() {
    const bytes = frame.data;
    for (let i = 0, j = 0; i < input.length; i++, j += 4) {
      const level = showInput ? input[i] : y[input[i]];
      bytes[j] = bytes[j+1] = bytes[j+2] = level;
      bytes[j+3] = 255;
    }
    ctx.putImageData(frame, 0, 0);
  }
  function graph() {
    const c = chart.getContext("2d");
    const w = chart.width, h = chart.height, padding = 10;
    const X = x => padding + x/255*(w-2*padding);
    const Y = x => h - padding - x/255*(h-2*padding);
    c.fillStyle = "#f1f6f3";
    c.fillRect(0,0,w,h);
    c.beginPath();
    for (let i=0; i<=4; i++) {
      const x = X(255*i/4), v = Y(255*i/4);
      c.moveTo(x,padding); c.lineTo(x,h-padding);
      c.moveTo(padding,v); c.lineTo(w-padding,v);
    }
    c.strokeStyle = "#d7e3dd"; c.lineWidth = 2; c.stroke();
    c.beginPath(); c.moveTo(X(0),Y(0)); c.lineTo(X(255),Y(255));
    c.setLineDash([7,9]); c.strokeStyle = "#89ab9d"; c.stroke(); c.setLineDash([]);
    c.beginPath(); c.moveTo(X(0),h-padding);
    for (let i=0; i<256; i++) c.lineTo(X(i),Y(y[i]));
    c.lineTo(X(255),h-padding); c.closePath();
    const gradient = c.createLinearGradient(0,0,0,h);
    gradient.addColorStop(0,"rgba(0,151,99,.19)");
    gradient.addColorStop(1,"rgba(0,151,99,.015)");
    c.fillStyle = gradient; c.fill();
    c.beginPath();
    for (let i=0; i<256; i++) c.lineTo(X(i),Y(y[i]));
    c.strokeStyle = "#0a7054"; c.lineWidth = 6; c.lineJoin = "round"; c.stroke();
    if (mark) {
      c.beginPath(); c.moveTo(X(cursor),Y(0)); c.lineTo(X(cursor),Y(255));
      c.strokeStyle = "#76a294"; c.lineWidth = 2; c.stroke();
      c.beginPath(); c.arc(X(cursor),Y(y[cursor]),8,0,2*Math.PI);
      c.fillStyle = "#143d32"; c.fill(); c.strokeStyle = "white"; c.stroke();
    }
    set("coordinate", cursor + " → " + y[cursor]);
  }
  function line(label, value) {
    const row = document.createElement("div");
    row.className = "op";
    const left = document.createElement("span"), right = document.createElement("code");
    left.textContent = label; right.textContent = value;
    row.append(left, right); el("ops").append(row);
  }
  function refresh() {
    queued = false;
    try {
      const result = engine.emit(y,arch.value);
      const {found, normal, image, backend, decoded} = result;
      set("source",decoded.source);
      name = "proof-" + arch.value;
      set("file",name);
      set("size",image.length.toLocaleString("en-US") + " bytes");
      el("ops").replaceChildren();
      if (backend === "Arithmetic") {
        set("method","Arithmetic · x86-64");
        for (const k of decoded.seq) line(engine.ops[k].name,engine.ops[k].hex);
        if (!decoded.seq.length) line("Identity","unchanged");
        set("method-detail","Each row pairs an operation with its machine bytes in execution order. The ELF also includes a fixed input and output loop.");
      } else {
        set("method","Read-only lookup");
        line("Table size","256 bytes");
        for (const i of [0,128,255]) line("Pixel " + i, String(y[i]));
        const reason = arch.value === "x86_64" ? "No sequence of up to four operations matched." :
          "This architecture uses a fixed table reader.";
        set("method-detail", reason + " All 256 outputs sit on a separate, non-executable page.");
      }
      set("check","✓ 256 / 256 gray levels match");
      set("commands","chmod +x " + name + "\n./" + name + " < sample.gray > result.gray\ncmp result.gray expected.gray");
      const max = Math.max(1,found.tests,normal.tests);
      for (const [tag,count] of [["model",found.tests],["rule",normal.tests]]) {
        el("b-"+tag).style.width = (100*count/max) + "%";
        set("n-"+tag,count.toLocaleString("en-US"));
      }
      const status = found.seq === null ? "Neither order found a matching sequence." :
        found.tests === normal.tests ? "Both orders checked the same number of candidates." :
        (found.tests < normal.tests ? "Model order" : "Short code first") + " checked fewer candidates.";
      set("help", status + " Counts measure the arithmetic search for this curve only. Timing is separate.");
      graph(); picture();
      program = image;
      enable(true);
    } catch (err) { fail(err); }
  }
  function update(preset) {
    for (const b of buttons) b.setAttribute("aria-pressed",String(b.textContent===preset));
    enable(false);
    if (!queued) requestAnimationFrame(refresh);
    queued = true;
  }
  function select(label) {
    y = (choices[label] || flat).slice();
    cursor = 128; mark = false;
    update(label);
  }
  for (const label of Object.keys(choices)) {
    const b = document.createElement("button");
    b.textContent = label;
    b.onclick = () => select(label);
    el("presets").append(b);
    buttons.push(b);
  }
  el("reset").onclick = () => select(null);
  arch.onchange = () => { enable(false); refresh(); };
  el("original").onclick = () => {
    showInput = !showInput;
    set("original",showInput ? "Show output" : "Show input");
    el("original").setAttribute("aria-pressed",String(showInput));
    picture();
  };
  const clamp = x => Math.max(0,Math.min(255,Math.round(x)));
  function paint(ev) {
    const r = chart.getBoundingClientRect(), w = chart.width, h = chart.height;
    const x = clamp(255*((ev.clientX-r.left)*w/r.width-10)/(w-20));
    const v = clamp(255*((r.bottom-ev.clientY)*h/r.height-10)/(h-20));
    mark = true; cursor = x;
    if (!drag) { graph(); return; }
    if (drag.id !== ev.pointerId) return;
    if (drag.x !== undefined && x !== drag.x) {
      const start = drag.x, delta = x - start;
      for (let i=start; i!==x; i+=Math.sign(delta)) y[i] = clamp(drag.v+(i-start)*(v-drag.v)/delta);
    }
    y[x] = v; drag.x = x; drag.v = v;
    update(null);
  }
  chart.onpointerdown = ev => {
    if (drag || ev.button!==0) return;
    chart.setPointerCapture(ev.pointerId);
    drag = {id: ev.pointerId};
    paint(ev);
  };
  chart.onpointermove = paint;
  chart.onpointerup = ev => {
    if (drag && drag.id === ev.pointerId) { paint(ev); drag = null; }
  };
  chart.onlostpointercapture = ev => { if (drag && drag.id === ev.pointerId) drag = null; };
  chart.onkeydown = ev => {
    if (!["ArrowRight","ArrowLeft","ArrowUp","ArrowDown"].includes(ev.key)) return;
    ev.preventDefault(); mark = true;
    const d = ev.shiftKey ? 8 : 1;
    if (ev.key === "ArrowLeft" || ev.key === "ArrowRight") {
      cursor = clamp(cursor+(ev.key === "ArrowLeft" ? -d : d)); graph();
    } else {
      y[cursor] = clamp(y[cursor]+(ev.key === "ArrowDown" ? -d : d));
      update(null);
    }
  };
  function save(filename, bytes) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([bytes],{type:"application/octet-stream"}));
    a.download = filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 30000);
  }
  el("input").onclick = () => save("sample.gray",input);
  el("expected").onclick = () => save("expected.gray",input.map(x => y[x]));
  el("save-c").onclick = () => save("pixel.c",engine.recover(program,arch.value).source);
  el("download").onclick = () => save(name,program);
  select("High contrast");
}
studio().catch(fail);
