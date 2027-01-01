const el = id => document.getElementById(id);
const text = (id,value) => { el(id).textContent=value; };
const pixel = el("pixel"), desired = el("desired"), cursor = el("cursor"), preset = el("preset");
const hex = b => b.toString(16).padStart(2,"0");
const messages = {
  incorrect:"The arithmetic missed at least one gray level.",
  short:"The model stopped before it reached the target.",
  malformed:"The model produced an unrecognized word.",
  collapsed:"An earlier operation merged levels that need distinct outputs."
};
let result, goal, brain;
function report(err) {
  for (const name of ["writer","filter","request"]) el(name).disabled=true;
  el("error").hidden=false;
  text("error","Export halted. " + err.message);
}
function save(file,bytes) {
  const link=document.createElement("a");
  link.href=URL.createObjectURL(new Blob([bytes],{type:"application/octet-stream"}));
  link.download=file;
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),30000);
}
function trace() {
  const c=el("curve").getContext("2d"), axis=x=>16+688*x/255, y=v=>384-368*v/255;
  c.fillStyle="#f1f6f3"; c.fillRect(0,0,720,400);
  c.beginPath();
  for (let i=0;i<=4;i++) {
    c.moveTo(axis(i*255/4),16); c.lineTo(axis(i*255/4),384);
    c.moveTo(16,y(i*255/4)); c.lineTo(704,y(i*255/4));
  }
  c.strokeStyle="#dbe7e2"; c.lineWidth=2; c.stroke();
  for (const [label,stroke,dash,width] of [[goal,"#128063",[],9],[result.state,"#d16a1f",[13,9],5]]) {
    c.beginPath();
    for (let i=0;i<256;i++) c.lineTo(axis(i),y(label[i]));
    c.setLineDash(dash); c.strokeStyle=stroke; c.lineWidth=width; c.stroke();
  }
  const p=Number(pixel.value);
  c.setLineDash([]); c.strokeStyle="#64877e"; c.lineWidth=3;
  c.beginPath(); c.moveTo(axis(p),16); c.lineTo(axis(p),384); c.stroke();
  c.beginPath(); c.arc(axis(p),y(goal[p]),11,0,2*Math.PI);
  c.fillStyle="#162f29"; c.fill(); c.strokeStyle="white"; c.stroke();
  desired.value=goal[p];
  text("pos",p); text("value",goal[p]);
  text("observation","Predicted output at this level is " + result.state[p] + ".");
}
function matrix() {
  const grid=el("matrix"), current=Number(cursor.value), end=Number(cursor.max);
  grid.replaceChildren();
  for (let row=0;row<4;row++) {
    const item=result.steps[row], group=document.createElement("div"), op=document.createElement("div");
    group.className="word" + (item ? "" : " idle");
    op.className="op";
    op.textContent=!item ? "Unused" : current>=(row+1)*64 ? item.name : "Word "+(row+1);
    group.append(op);
    for (let byte=0;byte<8;byte++) {
      const octet=document.createElement("div"), label=document.createElement("span");
      const pos=row*64+byte*8, pad=item && byte>=item.length && current>=(row+1)*64;
      octet.className="octet"+(pad?" pad":"");
      const complete=item && current>=pos+8;
      label.textContent=complete?hex(item.slot[byte]):"··";
      octet.append(label);
      if (complete) octet.title="Byte "+(byte+1)+" · "+item.slot[byte].toString(2).padStart(8,"0");
      for (let bit=0;bit<8;bit++) {
        const dot=document.createElement("i");
        dot.className=!item || pos+bit>=current?"blank":pad?"padding":
          item.slot[byte] & (128>>bit)?"one":"zero";
        if (current>0 && current<end && pos+bit===current-1) dot.classList.add("latest");
        octet.append(dot);
      }
      group.append(octet);
    }
    grid.append(group);
  }
  text("progress",current+" / "+end);
  const idx=current-1;
  if (current>0 && current<end) {
    const val=(result.steps[idx>>>6].slot[(idx>>>3)&7]>>(7-(idx&7)))&1;
    text("detail","Word "+((idx>>>6)+1)+" · bit "+((idx&63)+1)+" = "+val);
  } else if (current===0) text("detail","First bit next");
  else text("detail",result.image ? (result.image.length-515)+" arithmetic bytes" : "No export");
  el("next").disabled=current===end; el("back").disabled=current===0;
}
function evaluate() {
  el("filter").disabled=true;
  try {
    result=brain.write(goal);
    cursor.max=result.steps.length*64;
    cursor.value=cursor.max;
    trace(); matrix();
    const matches=result.state.reduce((sum,x,i)=>sum+Number(x===goal[i]),0);
    text("summary",matches+" / 256 levels match");
    el("summary").className=result.image?"good":"miss";
    text("status",result.image ? "Verified arithmetic · "+result.image.length+"-byte Linux executable" :
         messages[result.status]);
    el("filter").disabled=!result.image;
    const run="chmod +x proof-brain\n./proof-brain < response.u8 > predicted";
    text("commands",run+(result.image?" &&\n  cmp predicted filter-x86_64":"\necho $?"));
    text("explain",result.image?"A silent cmp means the native writer reproduced every byte of the browser download." :
         "The native writer should exit with status 2 and leave an empty output file. Try another curve.");
  } catch (err) { report(err); }
}
function choose() {
  goal=Uint8Array.from(bundle.tasks[Number(preset.value)][1]);
  pixel.value=75;
  evaluate();
}
try {
  brain=readBrain(bundle);
  bundle.tasks.forEach(([name],i)=>preset.add(new Option(name,String(i))));
  text("digest",bundle.digest);
  preset.onchange=choose; el("reset").onclick=choose;
  pixel.oninput=trace;
  desired.oninput=()=>{goal[Number(pixel.value)]=Number(desired.value); evaluate();};
  cursor.oninput=matrix;
  el("back").onclick=()=>{ cursor.stepDown(); matrix(); };
  el("next").onclick=()=>{ cursor.stepUp(); matrix(); };
  el("whole").onclick=()=>{ cursor.value=cursor.max; matrix(); };
  el("request").onclick=()=>save("response.u8",goal);
  el("writer").onclick=()=>save("proof-brain",brain.elf);
  el("filter").onclick=()=>{ if (result.image) save("filter-x86_64",result.image); };
  el("request").disabled=false; el("writer").disabled=false;
  choose();
} catch (err) { report(err); }
