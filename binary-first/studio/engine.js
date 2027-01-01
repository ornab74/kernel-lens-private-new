// Independent browser implementation. Only verified grayscale filters are exportable.
function proofEngine(config) {
  const decode = text => Uint8Array.from(atob(text), c => c.charCodeAt(0));
  const ops = config.ops.map(op => ({...op, values: decode(op.curve)}));
  const domain = Uint8Array.from({length: 256}, (_, i) => i);
  const weights = new Float32Array(decode(config.weights).buffer);
  if (weights.length !== 159484 || ops.length !== 30) throw Error("Wrong model");
  const response = seq => seq.reduce((curve, i) => curve.map(x => ops[i].values[x]), domain);
  const hex = seq => seq.map(i => ops[i].hex).join("");
  const key = v => String.fromCharCode(...v);
  const less = (a, b) => a.seq.length - b.seq.length || a.code.length - b.code.length ||
    (a.code < b.code ? -1 : a.code > b.code ? 1 : 0);
  const all = new Map();
  function record(seq) {
    const values = response(seq), code = hex(seq), k = key(values), item = {seq, values, code};
    if (!all.has(k) || less(item, all.get(k)) < 0) all.set(k, item);
  }
  record([]);
  for (let i = 0; i < ops.length; i++) {
    record([i]);
    for (let j = 0; j < ops.length; j++) record([i, j]);
  }
  const index = Array.from(all.values()).sort(less);
  if (index.length !== 637) throw Error("Incomplete index");
  const mask = (1n << BigInt(index.length)) - 1n;
  const varies = Array(256).fill(0n), produces = Array(256).fill(0n);
  const compatible = Array.from({length: 256}, () => Array(256).fill(0n));
  const bits = index.map((_, i) => 1n << BigInt(i));
  const ranks = new Map(bits.map((bit,i) => [bit, i]));
  index.forEach(({values}, i) => {
    for (let x = 0; x < 256; x++) {
      if (x && values[x] !== values[x-1]) varies[x] |= bits[i];
      produces[values[x]] |= bits[i];
      compatible[x][values[x]] |= bits[i];
    }
  });

  function predict(y) {
    let z = new Float64Array(512);
    for (let i = 0; i < 256; i++) {
      const delta = i ? y[i]-y[i-1] : 0;
      z[i] = Math.fround((y[i]-127.5)/127.5);
      z[i+256] = Math.fround(Math.sign(delta)*Math.sqrt(Math.abs(delta))*.5);
    }
    let at = 0;
    for (const width of config.widths.slice(1)) {
      const next = new Float64Array(width);
      for (const input of z) {
        for (let j = 0; j < width; j++) next[j] += input*weights[at++];
      }
      for (let j = 0; j < width; j++) {
        const v = next[j]+weights[at++];
        next[j] = width === 124 ? Math.round(v*1000) : Math.max(0, v);
      }
      z = next;
    }
    return z;
  }

  function search(y, scores) {
    let first = mask, last = mask, tests = 0, prefixes = 0;
    for (let i = 0; i < 256; i++) {
      if (i && y[i-1] !== y[i]) first &= varies[i];
      last &= produces[y[i]];
    }
    const choices = index.filter((_, i) => first & bits[i]);
    const priority = ({seq}) => scores[seq[0] ?? 30]+scores[31+(seq[1] ?? 30)];
    if (scores) choices.sort((a,b) => priority(b)-priority(a));
    for (const a of choices) {
      prefixes++;
      let allowed = last;
      while (allowed) {
        const b = index[ranks.get(allowed & -allowed)];
        tests++;
        let x = 0;
        while (x < 256 && b.values[a.values[x]] === y[x]) x++;
        if (x === 256) return {seq: a.seq.concat(b.seq), tests, prefixes};
        allowed &= compatible[a.values[x]][y[x]];
      }
    }
    return {seq: null, tests, prefixes};
  }

  function materialize(y,arch,seq) {
    let image;
    if (arch === "x86_64" && seq !== null) {
      const prefix = decode(config.scalar);
      const body = hex(seq);
      image = new Uint8Array(prefix.length + body.length/2 + 1);
      image.set(prefix);
      for (let i = 0; i < body.length; i+=2)
        image[prefix.length + i/2] = Number.parseInt(body.slice(i,i+2),16);
      image[image.length-1] = 195;
      const data = new DataView(image.buffer);
      data.setUint32(96, image.length, true);
      data.setUint32(104, image.length, true);
    } else {
      const layout = config.layouts[arch];
      image = new Uint8Array(layout.size+256);
      image.set(decode(layout.prefix));
      image.set(y, layout.size);
    }
    return image;
  }

  function recover(image,arch) {
    // Infer the function only from the file. Reject any byte outside the two exact layouts.
    let seq = null, values;
    if (image.length === config.layouts[arch].size+256) {
      values = image.slice(-256);
    } else {
      const start = decode(config.scalar).length;
      if (arch !== "x86_64" || image.length <= start || image.length > start+33)
        throw Error("Unrecognized size");
      let code = Array.from(image.slice(start,-1),x => x.toString(16).padStart(2,"0")).join("");
      seq = [];
      while (code) {
        const id = ops.findIndex(op => code.startsWith(op.hex));
        if (id < 0 || seq.length >= 4) throw Error("Unrecognized arithmetic");
        seq.push(id); code = code.slice(ops[id].hex.length);
      }
      values = response(seq);
    }
    const original = materialize(values,arch,seq);
    if (image.length !== original.length || !image.every((x,i) => x===original[i]))
      throw Error("Unexpected program layout");
    const lines = ["unsigned char pixel(unsigned char x)", "{"];
    if (seq !== null) {
      for (const id of seq) lines.push("    x = " + ops[id].c + ";");
      lines.push("    return x;");
    } else {
      lines.push("    static const unsigned char curve[256] = {");
      for (let i=0; i<256; i+=16) lines.push("        " + values.slice(i,i+16).join(", ") + ",");
      lines.push("    };","    return curve[x];");
    }
    lines.push("}","");
    return {seq, values, source: lines.join("\n")};
  }
  function emit(y, arch) {
    if (!(y instanceof Uint8Array) || y.length !== 256 || !Object.hasOwn(config.layouts, arch))
      throw Error("Not a supported curve or target");
    const found = search(y,predict(y)), normal = search(y,null);
    const image = materialize(y,arch,found.seq);
    const decoded = recover(image,arch);
    if (!decoded.values.every((v,i) => v === y[i])) throw Error("Pixel response mismatch");
    const backend = decoded.seq === null ? "Data table" : "Arithmetic";
    return {found, normal, image, backend, decoded};
  }
  return {emit, recover, response, ops, decode};
}
