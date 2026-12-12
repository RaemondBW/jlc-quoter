// The pricing engine runs locally. Only validated component IDs may leave this page.
const worker = new Worker("engine-worker.js");
const requests = new Map();
let serial = 0;
function invoke(method,data) {
  return new Promise((resolve,reject)=>{
    const id=++serial;
    requests.set(id,{resolve,reject});
    worker.postMessage({id,method,data});
  });
}
worker.onmessage = ({data:{id,result,error}})=>{
  const task=requests.get(id);
  requests.delete(id);
  if(error)task.reject(Error(error));
  else task.resolve(result);
};
worker.onerror = event=>{
  for(const task of requests.values())task.reject(Error(event.message||"Cannot load pricing engine. Reload this page."));
  requests.clear();
};

const pricingEndpoint = ""; // Configured by scripts/build_pages.py
const partCache=new Map();
async function supplier(url){
  const res=await fetch(url,{credentials:"omit",referrerPolicy:"no-referrer",signal:AbortSignal.timeout(12000)});
  if(!res.ok)throw Error("Supplier lookup failed");
  return res.json();
}
async function partInfo(code){
  if(!/^C[1-9][0-9]{0,11}$/.test(code))return null;
  const cached=partCache.get(code);
  if(cached && Date.now()/1000-cached.fetched_at<900)return cached;
  let info;
  if(pricingEndpoint){
    info=await supplier(pricingEndpoint+"/parts/"+code).catch(()=>null);
    if(info?.lcsc!==code)info=null;
  }
  if(!info){
    const data=await supplier("https://jlcsearch.tscircuit.com/api/search?q="+code+"&limit=5").catch(()=>null);
    const m=data?.components?.find(c=>String(c.lcsc)===code.slice(1));
    if(!m)return null;
    info={lcsc:code,mfr:m.mfr||"",description:m.description||"",package:m.package||"",
      type:m.is_basic?"basic":m.is_preferred?"preferred":"extended",std_only:m.is_standard_only,
      jlc_price:m.price>0?Number(m.price):null,tht:/^plugin/i.test(m.package),jlc_detail:false,
      jlc_stock:null,mirror_stock:m.stock,stock_checked_at:m.stock_checked_at,fetched_at:Date.now()/1000};
  }
  partCache.set(code,info);
  return info;
}
async function lookupCodes(codes){
  const catalog={}, queue=[...new Set(codes)];
  async function consume(){
    while(queue.length){
      const code=queue.shift(), info=await partInfo(code);
      if(info)catalog[code]=info;
    }
  }
  await Promise.all(Array.from({length:Math.min(4,queue.length)},consume));
  return catalog;
}
function encodeFiles(files){
  return Promise.all(Object.entries(files).map(async ([key,file])=>{
    if(typeof file==="string")return [key,file];
    const value=await new Promise((resolve,reject)=>{
      const reader=new FileReader();
      reader.onload=()=>resolve(reader.result.split(",")[1]);
      reader.onerror=()=>reject(reader.error);
      reader.readAsDataURL(file);
    });
    return [key,value];
  })).then(Object.fromEntries);
}
let lastInput=null, chain=Promise.resolve();
function enqueue(fn){
  const promise=chain.then(fn);
  chain=promise.catch(()=>{});
  return promise;
}
async function runQuote(options={}){
  const staged=options.files||options.example?null:window.jlcqFiles?.();
  const prior=options.files||options.example||staged?.files?{}:lastInput;
  const input={...prior,...staged,...options};
  if(!input.files&&!input.example)throw Error("Select a design or pass files.");
  if(input.files)input.files=await encodeFiles(input.files);
  if(input.quantity!==undefined)input.qty=input.quantity;
  delete input.quantity;
  const ids=input.lookupParts&&input.files?.bom?await invoke("codes",{bom:input.files.bom}):[];
  const catalog={...await lookupCodes(ids),...input.catalog};
  const result=await invoke("report",{...input,catalog});
  if(!input.example)lastInput=input;
  return result;
}
window.browserQuote=(method,data)=>enqueue(()=>method==="report"?runQuote(data):invoke(method,data));
window.jlcq={
  quote:options=>enqueue(async()=>{
    const result=await runQuote(options);
    window.jlcqShow?.(result);
    return JSON.parse(JSON.stringify(result));
  }),
  batch:designs=>enqueue(async()=>{
    const results=[];
    for(const design of designs){
      try{
        if(!design.files)throw Error("Each design needs files.");
        results.push(await runQuote(design));
      }catch(error){results.push({name:design?.name,status:"error",error:error.message})}
    }
    const good=results.filter(r=>r.status!=="error");
    if(good.length)window.jlcqShow?.(good.at(-1));
    return JSON.parse(JSON.stringify(results));
  }),
  current:()=>JSON.parse(JSON.stringify(window.jlcqCurrent?.()||null)),
  parts:codes=>lookupCodes(codes)
};
