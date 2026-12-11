"use strict";
const $ = id => document.getElementById(id);
const money = n => n.toLocaleString("en-US",{style:"currency",currency:"USD"});
const escapeText = s => String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const paths = {
  reset:"M3 11a9 9 0 1 1 2 7M3 4v7h7", upload:"M12 16V3m-5 5 5-5 5 5M3 15v5h18v-5",
  download:"M12 3v13m-5-5 5 5 5-5M3 16v5h18v-5", search:"M16 16l5 5M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0", down:"m6 9 6 6 6-6"
};
const icon = name => `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name]}"/></svg>`;
document.querySelectorAll("[data-icon]").forEach(el=>el.innerHTML=icon(el.dataset.icon));
const groups = [
 ["Fabrication","Board specifications","base_material thickness color silk_color finish outer_copper_oz inner_copper_oz material brand"],
 ["Fabrication","Vias & routing","min_via via_covering via_plating via_in_pad min_hole_mm min_trace_mm impedance impedance_tolerance"],
 ["Fabrication","Edge features & machining","outline_tolerance castellated gold_fingers gold_fingers_bevel blind_slots countersink edge_plating press_fit backdrill"],
 ["Fabrication","Panel layout","panel designs panel_x panel_y panel_spacing_mm rails rail_mm no_xout"],
 ["Assembly","Assembly process","tier sides stencil_sides edge_rails nitrogen confirm_placement flex"],
 ["Assembly","Components & placement","parts_cost smt_joints tht_joints unique_basic unique_extended unique_preferred xray_components pre_reflow_joints extra_smt_joints extra_tht_joints"],
 ["Extras","Testing & reports","flying_probe kelvin_test impedance_report inspection_report confirm_production_file auto_confirm_file"],
 ["Extras","Marking & packaging","product_type appearance silkscreen_tech remove_order_number ul_marking barcode_2d package_box paper_between humidity_card"]
];
const labels = {
 width_mm:"Width",height_mm:"Height",qty:"Quantity",thickness:"PCB thickness",color:"Solder mask",silk_color:"Silkscreen color",
 finish:"Surface finish",outer_copper_oz:"Outer copper",inner_copper_oz:"Inner copper",material:"Material grade",brand:"Laminate brand",
 min_via:"Minimum via tier",via_in_pad:"Vias in pads (count)",min_hole_mm:"Smallest hole (mm)",min_trace_mm:"Smallest trace (mm)",
 impedance:"Impedance control",castellated:"Castellated holes",kelvin_test:"4-wire Kelvin test",ul_marking:"UL marking",barcode_2d:"2D barcode",
 no_xout:"Reject X-outs",paper_between:"Paper separators",panel:"Panelization",panel_x:"Boards across",panel_y:"Boards down",
 rail_mm:"Rail width (mm)",panel_spacing_mm:"Board spacing (mm)",designs:"Distinct designs",tier:"Assembly service",sides:"Assembly sides",
 smt_joints:"SMT joints / board",tht_joints:"THT joints / board",parts_cost:"Parts cost / board ($)",extra_smt_joints:"Spare SMT joints / order",
 extra_tht_joints:"Spare THT joints / order",xray_components:"X-ray parts / board",nitrogen:"Nitrogen reflow",unique_extended:"Unique extended parts",
 unique_basic:"Unique basic parts",unique_preferred:"Unique preferred parts",auto_confirm_file:"Automatic file confirmation"
};
const pretty = s => String(s).replaceAll("_"," ").replace(/^./,c=>c.toUpperCase());
const label = k=>labels[k] || pretty(k);
function display(k,v) {
 if(v===null) return k==="countersink"?"None":"Automatic";
 if(typeof v==="boolean")return v?"Yes":"No";
 const title={hasl_lead_free:"Lead-free HASL",hasl_leaded:"HASL with lead",enig:"ENIG",osp:"OSP",fr4:"FR-4",jlc:"JLCPCB",auto:"Automatic",kb:"KB",none:"None"};
 if(k==="layers")return v+" layers";
 if(k==="material")return v.toUpperCase();
 if(k.endsWith("_oz"))return v+" oz";
 if(["outline_tolerance","thickness","min_via"].includes(k))return (k==="outline_tolerance"?"±":"")+v+" mm";
 if(k==="impedance_tolerance")return "±"+v+"%";
 if(k==="countersink")return v+"°";
 if(k==="panel")return {none:"Single board",customer:"Customer panel",jlc:"Panel by JLCPCB"}[v];
 return title[v] || pretty(v);
}
let schema,state,token,quote,tab="All options",hasBom=false,notices=[],revision=0;
const section = k=>Object.hasOwn(schema.pcb,k)?"pcb":"pcba";
const value = k=>state[section(k)][k];
const initial = k=>schema[section(k)][k];
const basic=["width_mm","height_mm","layers","qty"];
const derived = "sides stencil_sides parts_cost smt_joints tht_joints unique_basic unique_extended unique_preferred xray_components extra_smt_joints extra_tht_joints".split(" ");
async function post(path,payload={}) {
 if(window.browserQuote)return window.browserQuote(path,{token,...payload});
 const response=await fetch("/"+path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({token,...payload})});
 if(!response.headers.get("content-type")?.includes("json"))throw Error("Open this workspace at 127.0.0.1 and try again.");
 const data=await response.json();
 if(!response.ok)throw Error(data.error);
 return data;
}
function control(k) {
 const v=value(k),opts=schema.choices[k],attrs=`data-key="${k}" aria-label="${label(k)}"`;
 if(hasBom && derived.includes(k))return "<span class='zero'>From BOM</span>";
 if(opts){
  const values=opts.includes(v)?opts:[...opts,v];
  return `<select ${attrs}>${values.map(item=>`<option ${item===v?"selected":""}>${escapeText(display(k,item))}</option>`).join("")}</select>`;
 }
 if(typeof v==="boolean")return `<div class="bool"><button role="switch" aria-checked="${v}" class="toggle ${v?"on":""}" ${attrs}></button>${v?"Yes":"No"}</div>`;
 const mm=["width_mm","height_mm"].includes(k);
 return `<div class="control"><input type="number" min="${["qty","designs","panel_x","panel_y"].includes(k)?1:0}" step="${mm||k.endsWith("_mm")||k==="parts_cost"?"any":1}" ${attrs} value="${escapeText(v)}">${mm?'<span class="suffix">mm</span>':""}</div>`;
}
function controls() {
 $("basic").innerHTML=basic.map(k=>`<label>${k==="qty"&&state.pcb.panel!=="none"?"Panels":label(k)}${control(k)}</label>`).join("");
 [...$("mode").children].forEach((el,i)=>{el.classList.toggle("active",Boolean(i)===state.enabled);el.setAttribute("aria-pressed",Boolean(i)===state.enabled)});
 table();
}
function table() {
 const query=$("search").value.toLowerCase().trim();
 const tabs=["All options","Fabrication",...(state.enabled?["Assembly"]:[]),"Extras","Changed"];
 if(!tabs.includes(tab))tab=tabs[0];
 $("tabs").innerHTML=tabs.map(t=>`<button class="${t===tab?"active":""}" aria-pressed="${t===tab}">${t}</button>`).join("");
 let n=0,rows="";
 for(const [category,name,keys] of groups){
  if(category==="Assembly"&&!state.enabled)continue;
  if(!["All options","Changed",category].includes(tab))continue;
  const show=keys.split(" ").filter(k=>(tab!=="Changed"||value(k)!==initial(k))&&
    [name,label(k),display(k,value(k)),k].join(" ").toLowerCase().includes(query));
  if(!show.length)continue;
  n+=show.length;
  rows+=`<tr class="group"><td colspan="3">${name}</td></tr>`;
  for(const k of show){
   const compare=(schema.choices[k]||typeof value(k)==="boolean")&&!(hasBom&&derived.includes(k));
   rows+=`<tr><td>${compare?`<button class="compare" data-compare="${k}" aria-expanded="false"><span>${icon("down")}</span>${label(k)}</button>`:`<span class="plain">${label(k)}</span>`}</td><td>${control(k)}</td><td data-impact="${k}"></td></tr>`;
  }
 }
 $("number").textContent=n;
 $("table").innerHTML=`<table><thead><tr><th>Option</th><th>Selection</th><th>Impact</th></tr></thead><tbody>${rows}</tbody></table>`+
 (!n?'<p style="padding:24px">No options match this filter.</p>':"");
 impacts();
}
function impacts(){
 document.querySelectorAll("[data-impact]").forEach(el=>{
  const k=el.dataset.impact;
  const delta=quote?.impact[k];
  el.className=delta?"impact":"zero";
  el.textContent=quote&&!quote.incomplete&&delta!=null?(delta>0?"+":"")+money(delta):"—";
  el.title="Default: "+display(k,initial(k));
 });
}
function categories(){
 const fab=quote.pcb.lines,asm=quote.pcba?.lines||[];
 return [
  ["PCB fabrication","#3b5ee8",fab.filter(l=>!l.key.startsWith("opt."))],
  ["Board options","#27b3b0",fab.filter(l=>l.key.startsWith("opt."))],
  ["Assembly","#9465d9",asm.filter(l=>l.key!=="parts")],
  ["Components","#f1ac45",asm.filter(l=>l.key==="parts")]
 ].filter(([, ,items])=>items.length);
}
const line=(title,note,amount)=>`<div class="flex line"><span>${escapeText(title)}<em>${escapeText(note)}</em></span>${money(amount)}</div>`;
const perPanel=()=>state.pcb.panel==="customer"&&state.pcb.panel_x*state.pcb.panel_y===1;
function breakdown(){
 const open=new Set([...$("fees").querySelectorAll("details[open]")].map(d=>d.dataset.name));
 $("fees").innerHTML=$("stack").innerHTML="";
 for(const [name,color,items] of categories()){
  const amount=items.reduce((s,l)=>s+l.amount,0);
  $("stack").innerHTML+=`<span style="flex:${amount};background:${color}" title="${name} · ${money(amount)}"></span>`;
  let detail=items.map(l=>line(l.label.replaceAll("_"," "),l.note,l.amount)).join("");
  if(name==="Components"&&quote.parts.length)detail=quote.parts.map(l=>line(l.part,`${l.buy} × $${l.unit.toFixed(4)} · ${l.joints} joints via ${l.joints_from}`,l.cost)).join("");
  $("fees").innerHTML+=`<details data-name="${name}" ${open.has(name)?"open":""}><summary class="flex"><span><i style="background:${color}"></i>${name}</span><b>${money(amount)}</b><span class="chev">${icon("down")}</span></summary>${detail}</details>`;
 }
 syncExpand();
}
function syncExpand(){
 $("expand").textContent=$("fees").querySelector("details:not([open])")?"Expand all":"Collapse all";
}
function render(){
 const unit=perPanel()?"panel":"board";
 $("caption").textContent=quote.incomplete?"Partial total · missing prices":"Estimated total";
 $("total").textContent=money(quote.total);
 $("each").textContent=`${money(quote.total/quote.count)} / ${unit} · ${quote.count} ${unit}${quote.count===1?"":"s"}${quote.tier?" · "+pretty(quote.tier):""}`;
 impacts();breakdown();
 const warnings=[...notices,...quote.warnings];
 $("notes").innerHTML=warnings.length?`<details ${quote.incomplete?"open":""}><summary>${warnings.length} quote note${warnings.length===1?"":"s"}</summary>${warnings.map(s=>`<p>${escapeText(s)}</p>`).join("")}</details>`:"";
 const rows=Object.entries(quote.breaks).filter(([,v])=>v!=null);
 const factor=quote.count/state.pcb.qty;
 const max=Math.max(...rows.map(([q,v])=>v/q));
 $("scale").innerHTML=`<div class="scaleRow heading"><span>${state.pcb.panel==="none"?"Qty":"Panels"}</span><span></span><span>Each</span><span>Total</span></div>`+
 rows.map(([q,v])=>`<button class="scaleRow ${+q===state.pcb.qty?"active":""}" data-qty="${q}"><span>${q}</span><div><i style="width:${100*v/q/max}%"></i></div><span>${money(v/q/factor)}</span><span>${money(v)}</span></button>`).join("");
 if(!rows.length)$("scale").textContent="Resolve missing component prices to compare quantities.";
 $("export").disabled=false;
}
function showError(err){
 $("error").hidden=false;$("error").textContent=err.message;
 $("total").textContent="—";$("each").textContent="Check quote settings";
 for(const id of ["fees","stack","scale","notes"])$(id).innerHTML="";
 quote=null;impacts();
}
async function refresh(){
 const id=++revision;
 $("export").disabled=true;
 $("error").hidden=true;
 try{
  const result=await post("quote",state);
  if(id!==revision)return;
  quote=result;render();
 }catch(err){if(id===revision)showError(err)}
}
async function compareOptions(button){
 const k=button.dataset.compare;
 const row=button.closest("tr");
 const open=button.getAttribute("aria-expanded")==="true";
 button.setAttribute("aria-expanded",String(!open));
 if(open){row.nextElementSibling.remove();return}
 const tr=row.parentElement.insertRow(row.sectionRowIndex+1);
 tr.className="comparison";
 const cell=tr.insertCell();
 cell.colSpan=3;cell.textContent="Comparing totals…";
 try{
  const options=await post("alternatives",{...state,key:k});
  cell.innerHTML=options.map(o=>{
   const total=o.total==null?"Unavailable":money(o.total);
   const tier=o.tier?pretty(o.tier):"PCB only";
   return `<button data-alternative="${k}" data-choice="${escapeText(JSON.stringify(o.value))}" class="${value(k)===o.value?"current":""}" ${o.total==null?"disabled":""}><span>${escapeText(display(k,o.value))}</span><span>${escapeText(o.warning||tier)}</span><b>${total}</b></button>`;
  }).join("");
 }catch(e){cell.textContent=e.message}
}
function change(k,v){
 document.querySelectorAll(".comparison").forEach(el=>el.remove());
 document.querySelectorAll(".compare").forEach(el=>el.setAttribute("aria-expanded","false"));
 state[section(k)][k]=v;
 if(k==="panel"||k==="qty")controls();else if(typeof v==="boolean"||tab==="Changed")table();
 refresh();
}
document.addEventListener("change",e=>{
 const el=e.target,k=el.dataset.key;if(!k)return;
 if(el.tagName==="SELECT")change(k,schema.choices[k][el.selectedIndex]??(el.selectedIndex===0?null:value(k)));
 else if(el.validity.valid&&el.value!=="")change(k,Number(el.value));
 else el.value=value(k);
});
document.addEventListener("click",e=>{
 const btn=e.target.closest("button");if(!btn)return;
 if(btn.dataset.compare)return compareOptions(btn);
 if(btn.dataset.alternative){
  change(btn.dataset.alternative,JSON.parse(btn.dataset.choice));
  table();return;
 }
 if(btn.classList.contains("toggle"))change(btn.dataset.key,!value(btn.dataset.key));
 if(btn.dataset.qty)change("qty",+btn.dataset.qty);
 if(btn.parentElement===$("tabs")){tab=btn.textContent;table()}
 if(btn.parentElement===$("mode")){state.enabled=btn===$("mode").lastElementChild;controls();refresh()}
});
$("search").oninput=table;
$("expand").onclick=()=>{const expand=!!$("fees").querySelector("details:not([open])");$("fees").querySelectorAll("details").forEach(d=>d.open=expand)};
$("fees").addEventListener("toggle",syncExpand,true);
function setup(upload,name){
 hasBom=upload?.bom||false;
 notices=upload?.warnings||[];
 state={pcb:{...schema.pcb,...(upload?upload.pcb:{width_mm:80,height_mm:60,qty:10,layers:4,finish:"enig"})},
        pcba:{...schema.pcba,...(upload?{}:schema.sample)},enabled:upload?hasBom:true};

 if(!upload)state.pcba.parts_cost=3.65;
 $("project").textContent=name;
 $("search").value="";tab="All options";controls();refresh();
}
$("reset").onclick=async()=>{try{token=(await post("start")).token;setup(null,"Example board · Manual inputs")}catch(e){showError(e)}};
$("import").onclick=()=>{$("fileerror").textContent="";$("dialog").showModal()};
$("close").onclick=()=>$("dialog").close();
function encode(file){
 return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(",")[1]);reader.onerror=reject;reader.readAsDataURL(file)});
}
$("files").onsubmit=async e=>{
 e.preventDefault();$("load").disabled=true;$("load").textContent="Reading files…";
 try{
  const files={},names=[];
  for(const [k,f] of new FormData(e.target))if(f.size){files[k]=await encode(f);names.push(f.name)}
  const session=await post("start");
  const data=await post("upload",{...files,token:session.token});
  token=session.token;setup(data,names.join(" · "));$("dialog").close();e.target.reset();
 }catch(err){$("fileerror").textContent=err.message}
 finally{$("load").disabled=false;$("load").textContent="Load quote"}
};
$("export").onclick=()=>{
 const rows=[["Category","Item","Value","USD"],["Order",$("caption").textContent,quote.count,quote.total]];
 for(const [name,,items] of categories())for(const l of items)rows.push([name,l.label,l.note,l.amount]);
 for(const [group,sub,keys] of [...groups,["Fabrication","Setup",basic.join(" ")]])
  for(const k of keys.split(" "))if((state.enabled||group!=="Assembly")&&!(hasBom&&derived.includes(k)))rows.push([sub,label(k),display(k,value(k)),""]);
 if(state.enabled)for(const l of quote.parts)rows.push(["BOM",l.part,l.buy,l.cost]);
 for(const warning of [...notices,...quote.warnings])rows.push(["Note",warning,"",""]);
 const csv=rows.map(row=>row.map(v=>'"'+String(v).replace(/^[=+@-]/,"'$&").replaceAll('"','""')+'"').join(",")).join("\r\n");
 const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([csv],{type:"text/csv"}));a.download="jlc-quote.csv";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
};
(async()=>{try{schema=window.browserQuote?await post("schema"):await (await fetch("/schema")).json();await $("reset").onclick()}catch(e){showError(e)}})();
