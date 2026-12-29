// SPDX-License-Identifier: GPL-2.0-only
(() => {
  "use strict";
  const $=id=>document.getElementById(id);
  const data=JSON.parse($("records").textContent);
  const panels={standard:"Main suite",applications:"Applications",exporter:"Node Exporter",postgres:"PostgreSQL",zram:"Zram writes",mounted:"Zram applications",joint:"Both changes",formatters:"Formatter variants",substitution:"Digit replacement",collectors:"Collector transfer"};
  const escape=s=>String(s).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");
  const count=x=>x.toLocaleString("en-US");
  const pct=(x,d=2)=>Math.abs(x)<0.5*10**-d ? "0."+("0".repeat(d))+"%" : (x<0?"−":"+")+Math.abs(x).toFixed(d)+"%";
  const pp=(x,d=2)=>x==null?"—":x.toFixed(d)+" pp";
  const tone=x=>Math.abs(x)<.005 ? "" : x<0?"down":"up";
  const label=s=>`<small class="mobile">${s}</small>`;
  const value=(text,x,content)=>`<span class="value ${tone(x)}">${label(text)}${content||pct(x)}</span>`;
  const first=obj=>Object.keys(obj)[0];
  const owns=(obj,k)=>Object.prototype.hasOwnProperty.call(obj,k);
  let panel="standard",key="tuned",row;
  const stat=(name,n,caption)=>`<div><span>${name}</span><b>${n}</b><span>${caption}</span></div>`;
  function showBuilds(){
    const list=data.panels[panel],all=Object.values(list);
    const max=Math.max(.001,...all.map(d=>-d.estimates.kernel.cost_pct));
    const pos=Math.max(...all.map(d=>d.estimates.kernel.cost_pct));
    const scale=Math.max(max/.83,pos/.13);
    $("panels").innerHTML=Object.entries(panels).filter(([k])=>data.panels[k]).map(([k,title])=>{
      const p=data.panels[k],size=p[first(p)].size;
      return `<button data-panel="${k}" type="button" aria-pressed="${k===panel}">${title}<small>${size}</small></button>`;
    }).join("");
    $("scope").textContent=`${all.length} build${all.length===1?"":"s"} · ${row.size} jobs per guest`;
    $("builds").innerHTML=all.map(d=>{
      const k=d.estimates.kernel,t=d.estimates.total,x=k.cost_pct;
      const width=100*Math.abs(x)/scale;
      const desc=`${d.title}, ${d.build} versus ${d.reference}, kernel ${pct(x,3)}, with userspace ${pct(t.cost_pct,3)}, ${k.lower} of ${d.pairs} pairs lower, error ${pp(d.mae,3)}`;
      return `<button type="button" class="build-grid build" data-build="${escape(d.build)}" aria-label="${escape(desc)}" aria-pressed="${d.build===key}">
        <span>${escape(d.title)}<small>${escape(d.build)} / ${escape(d.reference)}</small></span>
        <span class="value spark ${tone(x)}">${label("Kernel")}<span class="rail" aria-hidden="true"><i style="width:${width}%;left:${x<0?86-width:86}%"></i></span><strong>${pct(x,2)}</strong></span>
        ${value("Total",t.cost_pct)}
        <span class="pairs">${label("Lower")}${k.lower}/${d.pairs}</span>
        <span class="value">${label("Error")}${pp(d.mae)}</span>
      </button>`;
    }).join("");
    $("caption").textContent="Select a build to inspect the jobs. Each row uses its own reference kernel. “Pairs lower” counts pairs with fewer kernel instructions. Error is the mean absolute forecast error in percentage points (pp).";
  }

  function renderStats(){
    const k=row.estimates.kernel,t=row.estimates.total;
    const scores=Object.keys(row.predicted);
    const zero=scores.reduce((a,n)=>a+Math.abs(row.jobs[n].kernel.cost_pct),0)/scores.length;
    $("subject").textContent=row.title;
    $("context").textContent=`${row.arch} · ${key} compared with ${row.reference}`;
    $("indicators").innerHTML=stat("Kernel instructions",pct(k.cost_pct,3),`Range ${pct(k.low_pct)} to ${pct(k.high_pct)}`)
      +stat("Including userspace",pct(t.cost_pct,3),`${t.lower} of ${row.pairs} pairs lower`)
      +(scores.length?stat(`Error on ${scores.length} scored jobs`,pp(row.mae,3),`Predicting no change gave ${pp(zero,3)}`)
        :stat("Jobs with lower cost",`${Object.values(row.jobs).filter(j=>j.kernel.cost_pct<0).length} of ${row.size}`,"Median kernel instructions"));
    $("note").textContent=row.note+" Open any workload for the original counts.";
    $("scored").disabled=!scores.length||scores.length===row.size;
    $("order").options[0].disabled=!scores.length;
    if(!scores.length&&$("order").value==="error")$("order").value="lowest";
    const details=[["Measured image",row.image],["Reference image",row.baseline],["Journal head",data.journal],["Matched results",data.measurements]];
    if(row.module)details.unshift(["Changed zram.ko",row.module.candidate.sha256],["Original zram.ko",row.module.baseline.sha256]);
    $("ids").innerHTML=`<p>For each pair we sum the counts of all jobs in one guest, then calculate the percentage change from its paired reference guest. The summary reports the median of those percentages. The job rows use the same calculation on one job at a time. Ranges are observed minima and maxima. A lower count in a single pair may reflect run variation.</p>
        <p>Each comparison uses a separate matched configuration. Several comparisons within a group share a reference guest. The recorded panels cover different applications. Any weighted mix is a separate calculation. The job forecasts concern kernel instructions only. A dash indicates that the job has no scored forecast for this comparison.</p>
        <p>Export data saves this comparison as JSON with its trial IDs, raw counts, forecasts and SHA-256 digests. Kernel Lens uses exact file digests for source lookup. A shared boot image can have different driver modules.</p>`
      +details.map(([t,v])=>`<p>${t}<code>${escape(v)}</code></p>`).join("");
    $("identity").open=false;
  }

  function detail(job){
    const k=job.kernel,t=job.total;
    const numbers=k.before.map((v,i)=>`<tr><td>${i+1}</td><td>${count(v)}</td><td>${count(k.after[i])}</td>
      <td class="${tone(k.runs[i])}">${pct(k.runs[i],3)}</td><td>${count(t.before[i])}</td><td>${count(t.after[i])}</td>
      <td class="${tone(t.runs[i])}">${pct(t.runs[i],3)}</td>
      ${job.control?`<td>${count(job.control.kernel.after[i])}</td><td>${pct(job.control.kernel.runs[i],3)}</td>`:""}
      ${job.contrasts?`<td>${count(job.contrasts.kernel.kernel.after[i])}</td><td>${count(job.contrasts.driver.kernel.after[i])}</td><td>${job.interaction.kernel.runs[i].toFixed(3)}</td>`:""}</tr>`).join("");
    const note=job.read?`<p>${escape(job.codec)} · ${count(job.same)} of ${count(job.pages)} pages uniform. Direct reads changed kernel cost by ${pct(job.read.kernel.cost_pct,3)}. Write counts appear below.</p>`:
      job.control?`<p>Original against original · ${job.noise.toFixed(3)}% median absolute kernel change. The last two columns show the second original boot and its change against the same reference. Changes near this level are inconclusive.</p>`:
      job.contrasts?`<p>Four matched boots per group. Kernel cost changed by ${pct(job.contrasts.kernel.kernel.cost_pct,3)} with only the image changed and ${pct(job.contrasts.driver.kernel.cost_pct,3)} with only the driver changed. The driver added ${pct(job.contrasts.driver_on_kernel.kernel.cost_pct,3)} on the optimized image. The final three columns show single-change kernel counts and deviation from additivity in percentage points.</p>`:"";
    return `<div class="facts">${note}<p>Kernel counts fell in ${k.lower} of ${row.pairs} pairs. The median change was ${pct(k.cost_pct,3)}, with an observed range of ${pct(k.low_pct,3)} to ${pct(k.high_pct,3)}.</p>
      <div class="scroller" tabindex="0" role="region" aria-label="Matched counts for ${escape(job.title)}">
        <table><thead><tr><th>Pair</th><th>Kernel before</th><th>Kernel after</th><th>Change</th><th>Total before</th><th>Total after</th><th>Change</th>${job.control?"<th>Repeat kernel</th><th>Control</th>":""}${job.contrasts?"<th>Image only</th><th>Driver only</th><th>Interaction (pp)</th>":""}</tr></thead>
        <tbody>${numbers}</tbody></table></div></div>`;
  }

  function renderRows(){
    const q=$("query").value.toLowerCase().trim(),order=$("order").value;
    const items=Object.entries(row.jobs).map(([id,d])=>{
      const p=row.predicted[id],x=d.kernel.cost_pct;
      return {id,d,p,x,e:p==null?null:Math.abs(p-x)};
    }).filter(a=>(!$("scored").checked||a.p!=null)&&
       (!q||(a.id+" "+a.d.title).toLowerCase().includes(q)));
    items.sort((a,b)=>{
      const difference=order==="name"?0:order==="error"?(b.e??-1)-(a.e??-1):(order==="highest"?b.x-a.x:a.x-b.x);
      return difference||a.d.title.localeCompare(b.d.title,"en");
    });
    $("rows").innerHTML=items.map(({id,d,p,x,e})=>{
      const desc=`${d.title}, forecast ${p==null?"unscored":pct(p,3)}, kernel ${pct(x,3)}, with userspace ${pct(d.total.cost_pct,3)}, error ${pp(e,3)}`;
      return `<details class="job" data-job="${escape(id)}"><summary class="job-grid" aria-label="${escape(desc)}">
        <span>${escape(d.title)}</span>
        <span>${label("Forecast")}${p==null?"—":pct(p)}</span>
        ${value("Kernel",x)}${value("Total",d.total.cost_pct)}
        <span>${label("Error")}${pp(e)}</span></summary>${detail(d)}</details>`;
    }).join("");
    $("status").textContent=items.length?`Showing ${items.length} of ${row.size} workloads. Filters change the list only.`:"No workloads match. Clear the filter to view more.";
  }

  const weightEditor=createWorkloadEditor({$,data,panels,pct,count,escape});
  function load(){
    const [p,k]=location.hash.slice(1).split("/");
    panel=owns(data.panels,p)?p:owns(data.panels,"standard")?"standard":first(data.panels);
    const all=data.panels[panel];
    key=owns(all,k)?k:owns(all,key)?key:owns(all,"tuned")?"tuned":first(all);
    row=all[key];
    $("scored").checked=false;
    $("query").value="";
    $("order").value="error";
    showBuilds();
    weightEditor(panel,row);
    renderStats();
    renderRows();
  }
  $("panels").onclick=event=>{
    const p=event.target.closest("[data-panel]")?.dataset.panel;
    if(p&&p!==panel)location.hash=p+"/"+(owns(data.panels[p],key)?key:"tuned");
  };
  $("builds").onclick=event=>{
    const b=event.target.closest("[data-build]")?.dataset.build;
    if(b&&b!==key)location.hash=panel+"/"+b;
  };
  $("query").oninput=$("scored").onchange=$("order").onchange=renderRows;
  $("export").onclick=()=>{
    const result={release:data.release,journal:data.journal,metric:data.metric,measurements:data.measurements,comparison:row};
    const link=document.createElement("a");
    link.download=`kernel-lens-${panel}-${key}.json`;
    link.href=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)+"\n"],{type:"application/json"}));
    link.click();
    setTimeout(()=>URL.revokeObjectURL(link.href),5000);
  };
  addEventListener("hashchange",load);
  load();
})();
