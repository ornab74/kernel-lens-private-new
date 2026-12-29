// SPDX-License-Identifier: GPL-2.0-only
// Only combine panels with distinct trial IDs and the same builds on both sides.
"use strict";
function createWorkloadEditor({$,data,panels,pct,count,escape}){
  const primary=["standard","applications","exporter","postgres"];
  const sessions=new Map();
  let panel,row,groups,weights,current=null;
  function candidates(){
    const names=primary.includes(panel)?primary:[panel];
    const seen=new Set();
    const result=[];
    for(const id of names){
      const d=data.panels[id]?.[row.build];
      if(!d||d.module||d.panel!==id||d.reference!==row.reference||d.build!==row.build||
         d.arch!==row.arch||d.image!==row.image||d.baseline!==row.baseline)continue;
      if(d.pairs!==d.base.length||d.pairs!==d.changes.length)throw Error("Missing trial IDs");
      for(const trial of [...d.base,...d.changes]){
        if(seen.has(trial))throw Error("A trial appears twice in the mix");
        seen.add(trial);
      }
      result.push([id,d]);
    }
    return result;
  }
  function stats(items,k){
    const ratios=items.map(s=>100*(s[k+1]-s[k])/s[k]).sort((a,b)=>a-b);
    const n=ratios.length;
    return {min:ratios[0],median:(ratios[(n-1)>>1]+ratios[n>>1])/2,max:ratios[n-1]};
  }
  function totals(){
    const blocks=[],pieces=[],selected=[];
    let units=0,jobs=0;
    for(const [id,d] of groups){
      const active=Object.entries(weights[id]).filter(([,v])=>v);
      if(!active.length)continue;
      units+=active.reduce((s,[,v])=>s+v,0);
      jobs+=active.length;
      const pairs=Array.from({length:d.pairs},(_,i)=>{
        const sums=[0,0,0,0];
        for(const [name,m] of active){
          const j=d.jobs[name];
          sums[0]+=m*j.kernel.before[i]; sums[1]+=m*j.kernel.after[i];
          sums[2]+=m*j.total.before[i]; sums[3]+=m*j.total.after[i];
        }
        if(!sums.every(x=>x>0&&Number.isSafeInteger(x)))throw Error("Inexact count");
        return {reference:d.base[i],candidate:d.changes[i],counts:sums};
      });
      blocks.push({panel:id,weights:Object.fromEntries(active),pairs});
      selected.push(pairs);
      pieces.push([id,pairs.reduce((total,a)=>total+a.counts[2],0)/pairs.length]);
    }
    if(!blocks.length)return null;
    // Retain the original matched indices within a panel. Distinct panels have
    // no common index, so report an envelope using every choice of one pair each.
    let combinations=[[0,0,0,0]];
    for(const pairs of selected){
      combinations=combinations.flatMap(old=>pairs.map(p=>old.map((x,i)=>{
        const sum=x+p.counts[i];
        if(!Number.isSafeInteger(sum))throw Error("Inexact aggregate");
        return sum;
      })));
    }
    const scope=blocks.length===1?"within-panel":"cross-panel";
    const result={schema:1,release:data.release,journal:data.journal,measurements:data.measurements,
        panel,build:row.build,reference:row.reference,image:row.image,baseline:row.baseline,
        arch:row.arch,scope,kind:"Weighted guest instruction counts from earlier trials. No new execution.",
        columns:["kernel_before","kernel_after","total_before","total_after"],
        blocks,jobs,units,combinations:combinations.length,kernel:stats(combinations,0),total:stats(combinations,2)};
    return {pieces,result};
  }
  function update(message=""){
    const value=message?null:totals();
    current=value?.result||null;
    $("weight-save").disabled=!value;
    $("weight-shares").replaceChildren();
    $("weight-count").textContent="";
    if(!current){
      $("weight-metrics").innerHTML=`<p>${escape(message||"Give at least one job a positive weight to calculate a result.")}</p>`;
      $("weight-method").textContent="";
      return;
    }
    const {jobs,units,combinations,kernel,total,blocks}=current;
    const metric=(title,x)=>`<div><span>${title}</span><b class="${x.median<0?'down':x.median>0?'up':''}">${pct(x.median,3)}</b><small>${pct(x.min,3)} to ${pct(x.max,3)}</small></div>`;
    $("weight-metrics").innerHTML=metric("Kernel instructions",kernel)+metric("Including userspace",total)
      +`<div><span>Weighted workload</span><b>${count(units)} ${units===1?"run":"runs"}</b><small>${jobs} distinct ${jobs===1?"job":"jobs"} · ${blocks.length} ${blocks.length===1?"panel":"panels"}</small></div>`;
    if(value.pieces.length>1){
      const sum=value.pieces.reduce((s,[,x])=>s+x,0);
      const title="Share of average reference instructions, including userspace";
      $("weight-shares").innerHTML=`<p>${title}</p><div class="weight-strip" aria-hidden="true">`
        +value.pieces.map(([n,x])=>`<i class="wt-${n}" style="width:${100*x/sum}%"></i>`).join("")
        +"</div><div class='weight-key'>"
        +value.pieces.map(([n,x])=>`<span><i class="wt-${n}"></i>${escape(panels[n])} ${(100*x/sum).toFixed(1)}%</span>`).join("")+"</div>";
    }
    $("weight-count").textContent="Set each job to 0–100 repetitions. Zero removes it. Search changes only the list.";
    const rule=blocks.length===1?`These ranges cover ${combinations} measured pairs. Each pair keeps all its jobs together.`:
        `These panels ran in separate guests. The ranges cover ${count(combinations)} calculated combinations of one pair per panel. They are not additional trials or confidence intervals.`;
    $("weight-method").textContent="For each pair, the calculator multiplies instruction counts by repetitions, adds the counts and computes the percentage change. It shows the median, minimum and maximum. "+rule+" The calculation assumes the same cost per repetition. It cannot predict interactions between jobs or elapsed time.";
  }
  function filter(){
    const query=$("weight-query").value.trim().toLowerCase();
    let shown=0;
    for(const group of $("weight-jobs").querySelectorAll(".weight-group")){
      let n=0;
      for(const label of group.querySelectorAll("label")){
        label.hidden=!label.dataset.search.includes(query)||
           ($("weight-active").getAttribute("aria-pressed")==="true"&&label.querySelector("input").valueAsNumber===0);
        if(!label.hidden)n++;
      }
      group.hidden=n===0;
      shown+=n;
    }
    $("weight-empty").hidden=shown!==0;
    $("weight-empty").textContent=query?"No matching jobs. Try a shorter search or show all jobs.":
      "No selected jobs. Turn off Selected only to see all jobs.";
  }
  function list(){
    $("weight-query").value="";
    $("weight-active").setAttribute("aria-pressed","false");
    $("weight-jobs").innerHTML=groups.map(([id,d])=>{
      const arr=Object.entries(d.jobs).sort((a,b)=>a[1].title.localeCompare(b[1].title,"en"));
      return `<div class="weight-group"><h3>${escape(panels[id])}</h3><div>`+arr.map(([name,item])=>{
        const title=escape(item.title),needle=escape((panels[id]+" "+name+" "+item.title).toLowerCase());
        return `<label data-search="${needle}"><span>${title}</span><input type="number" inputmode="numeric" min="0" max="100" step="1" required value="${weights[id][name]}" data-group="${id}" data-code="${escape(name)}" aria-label="${title} repetitions"></label>`;
      }).join("")+"</div></div>";
    }).join("")+'<p id="weight-empty" hidden>No matching jobs. Try a shorter search.</p>';
    $("weight-jobs").scrollTop=0;
    update();
  }
  function reset(which){
    for(const [id,d] of groups){
      weights[id]=Object.fromEntries(Object.keys(d.jobs).map(n=>[n,Number(which==="all"||which===id)]));
    }
    list();
  }
  $("weight-query").oninput=filter;
  $("weight-active").onclick=()=>{
    const el=$("weight-active");
    el.setAttribute("aria-pressed",el.getAttribute("aria-pressed")==="true"?"false":"true");
    filter();
  };
  $("weight-jobs").onchange=filter;
  $("weight-panel").onclick=()=>reset(panel);
  $("weight-clear").onclick=()=>reset("");
  $("weight-all").onclick=()=>reset("all");
  $("weight-jobs").oninput=()=>{
    const fields=$("weight-jobs").querySelectorAll("input");
    for(const input of fields){
      if(!input.validity.valid||!Number.isSafeInteger(input.valueAsNumber)){
        update("Use a whole number from 0 to 100 for "+input.getAttribute("aria-label")+".");
        return;
      }
    }
    for(const input of fields)weights[input.dataset.group][input.dataset.code]=input.valueAsNumber;
    update();
  };
  $("weight-save").onclick=()=>{
    if(!current)return;
    const a=document.createElement("a");
    a.download=`kernel-lens-mix-${row.build}-${panel}.json`;
    a.href=URL.createObjectURL(new Blob([JSON.stringify(current,null,2)+"\n"],{type:"application/json"}));
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),5000);
  };
  return function select(name,build){
    panel=name;row=build;
    const el=$("weights");
    el.hidden=true;
    if(row.module||!("base" in row)||!("changes" in row)){el.open=false;return}
    groups=candidates();
    if(!groups.some(([id])=>id===panel))return;
    el.hidden=false;
    const tag=panel+"/"+row.build;
    const size=groups.reduce((n,[,d])=>n+d.size,0);
    $("weight-tag").textContent=`${size} jobs available`;
    $("weight-all").hidden=groups.length===1;
    $("weight-pair").textContent=row.build+" / "+row.reference;
    $("weight-lead").textContent="Try different repetitions of recorded jobs. Each comparison remembers your choices until you close or reload this page.";
    if(sessions.has(tag)){
      weights=sessions.get(tag);
      list();
    }else{
      weights={};sessions.set(tag,weights);reset(panel);
    }
  };
}
