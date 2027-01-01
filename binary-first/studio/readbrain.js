// Read the known layout of this project's ELF. No machine code runs in JavaScript.
function readBrain(bundle) {
  const elf = Uint8Array.from(atob(bundle.elf), x => x.charCodeAt(0));
  const at = bundle.offset;
  if (elf.length !== 1487872 || new Uint16Array(Uint8Array.of(1,0).buffer)[0] !== 1)
    throw Error("This reader requires little-endian typed arrays and the original native file.");
  const number = (key,n) => new Float64Array(elf.buffer,at[key],n);
  const coeff = (key,n) => new Float32Array(elf.buffer,at[key],n);
  const levels = number("levels",256), delta = number("steps",511);
  const first = coeff("first",773*224), second = coeff("second",225*160);
  const mean = number("mean",160), scale = number("scale",160);
  const base = coeff("base",161*544), carry = coeff("carry",64*544);
  const out = coeff("out",64*544), bias = number("final",64);
  const ramp = elf.slice(at.current,at.current+256);
  const words = bundle.names.map((name,i) => {
    const start = at.words+272*i;
    return {name, slot: elf.slice(start,start+8), length: elf[start+8],
            curve: elf.slice(start+16,start+272)};
  });
  const arraysEqual = (x,y) => x.length===y.length && x.every((b,i) => b===y[i]);
  function features(state,target,step) {
    const present = new Int16Array(256).fill(-1);
    for (let i=0;i<256;i++) {
      const x = state[i];
      if (present[x] >= 0 && present[x] !== target[i]) return null;
      present[x] = target[i];
    }
    const result = new Float64Array(772);
    let last = present.find(x=>x>=0);
    for (let i=0;i<256;i++) {
      const value = present[i] < 0 ? last : present[i];
      result[i] = levels[value];
      result[256+i] = delta[255+value-last];
      result[512+i] = present[i] < 0 ? 0 : 1;
      last = value;
    }
    result[768+step] = 4;
    return result;
  }
  function dense(x,matrix,count,relu) {
    const values = new Float64Array(count);
    let p = 0;
    for (let i=0;i<x.length;i++) {
      if (!x[i]) { p+=count; continue; }
      for (let j=0;j<count;j++) values[j] += x[i]*matrix[p++];
    }
    for (let j=0;j<count;j++) {
      const value = values[j]+matrix[p++];
      values[j] = relu ? Math.max(value,0) : value;
    }
    return values;
  }
  function generate(x) {
    const z = dense(dense(x,first,224,true),second,160,true);
    for (let i=0;i<160;i++) z[i] = (z[i]-mean[i])/scale[i];
    const accum = dense(z,base,544,false);
    const slot = new Uint8Array(8);
    for (let k=0;k<64;k++) {
      const start = k*544;
      let even = 0, odd = 0;
      for (let j=0;j<544;j+=2) {
        even += Math.max(0,accum[j])*out[start+j];
        odd += Math.max(0,accum[j+1])*out[start+j+1];
      }
      const yes = (even+odd+bias[k]) > 0.0000005;
      if (yes) slot[k>>>3] |= 128 >> (k & 7);
      const sign = yes ? 1 : -1;
      for (let j=0;j<544;j++) accum[j] += sign*carry[start+j];
    }
    return slot;
  }
  function file(steps,target) {
    // Independently check the entire sequence before placing any bytes in an export.
    let state = ramp, size = 515;
    for (const step of steps) {
      if (step.name === "STOP") break;
      const word = words.find(w=>arraysEqual(w.slot,step.slot));
      if (!word) throw Error("Word did not pass recognition.");
      state = state.map(x=>word.curve[x]);
      size += word.length;
    }
    if (!arraysEqual(state,target) || size>547) throw Error("Unverified result.");
    const image = new Uint8Array(size);
    image.set(elf.subarray(at.prefix,at.prefix+514));
    let pos = 514;
    for (const step of steps) {
      if (step.name === "STOP") break;
      image.set(step.slot.subarray(0,step.length),pos);
      pos += step.length;
    }
    image[pos] = 195;
    const header = new DataView(image.buffer);
    header.setUint32(96,size,true);
    header.setUint32(104,size,true);
    return image;
  }
  function write(target) {
    if (!(target instanceof Uint8Array) || target.length!==256) throw Error("Expected 256 levels.");
    let state = ramp;
    const steps = [];
    let status = "incorrect";
    for (let k=0;k<4;k++) {
      const x = features(state,target,k);
      if (x===null) { status = "collapsed"; break; }
      const slot = generate(x);
      if (!slot.some(Boolean)) {
        steps.push({slot,length:0,name:"STOP"});
        status = "short";
        break;
      }
      const op = words.find(w=>arraysEqual(slot,w.slot));
      if (!op) {
        steps.push({slot,length:8,name:"Invalid word"});
        status = "malformed";
        break;
      }
      steps.push({slot,length:op.length,name:op.name});
      state = state.map(v=>op.curve[v]);
    }
    if (status!=="malformed" && arraysEqual(state,target)) status = "exact";
    const image = status==="exact" ? file(steps,target) : null;
    return {steps, state, status, image};
  }
  return {write,elf};
}
