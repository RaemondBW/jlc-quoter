// Public read-only lookup. No arbitrary URLs, request bodies or client headers forwarded.
const origin = "https://raemond.com";
const headers = {"Access-Control-Allow-Origin":origin, "Content-Type":"application/json"};
async function get(url) {
  const response = await fetch(url, {headers:{Accept:"application/json"}, signal:AbortSignal.timeout(8000)});
  if (!response.ok) return null;
  return response.json();
}
export async function lookup(code) {
  const [detail, lcsc, mirror] = await Promise.all([
    get("https://cart.jlcpcb.com/shoppingCart/smtGood/getComponentDetail?componentCode="+code),
    get("https://wmsc.lcsc.com/ftps/wm/product/detail?productCode="+code),
    get("https://jlcsearch.tscircuit.com/api/search?q="+code+"&limit=5")
  ].map(p=>p.catch(()=>null)));
  const d = detail?.data?.componentCode===code ? detail.data : null;
  const l = lcsc?.result?.productCode===code ? lcsc.result : null;
  const m = mirror?.components?.find(c=>String(c.lcsc)===code.slice(1));
  if (!d && !l && !m) return null;
  const pkg = l?.encapStandard || m?.package || d?.componentSpecificationEn || "";
  const ladder = rows=>rows.filter(([n,p])=>Number.isInteger(n)&&n>0&&Number.isFinite(p)&&p>0).sort((a,b)=>a[0]-b[0]);
  const jlc = ladder((d?.prices||[]).map(p=>[+p.startNumber,+p.productPrice]));
  const pins=l?.paramVOList?.find(p=>p.paramNameEn?.toLowerCase()==="number of pins");
  return {
    lcsc:code, fetched_at:Date.now()/1000, jlc_detail:!!d, mfr:l?.productModel||m?.mfr||d?.componentModelEn||"",
    package:pkg, description:l?.productNameEn||m?.description||d?.describe||"",
    type:m?.is_preferred?"preferred":m?.is_basic||d?.componentLibraryType==="base"?"basic":
      m||d?.componentLibraryType==="expand"?"extended":"",
    ladder:ladder((l?.productPriceList||[]).map(p=>[+p.ladder,+p.usdPrice])),
    stock:l?.stockNumber??null, moq:+l?.minBuyNumber||1, pins:parseInt(pins?.paramValueEn)||null,
    tht:d?.assemblyProcess==="THT"||/through hole|^plugin/i.test(pkg),
    jlc_ladder:jlc,jlc_price:jlc[0]?.[1]??d?.initialPrice??m?.price??null,
    jlc_stock:Number.isInteger(d?.stockCount)?d.stockCount:null,
    jlc_loss:d?.lossNumber??null, jlc_least:d?.leastNumber??null,
    xray:d?.xrayFlag??null, std_only:d?d.componentProductType===2:m?.is_standard_only??null
  };
}
export default {
  async fetch(request,env,ctx) {
    const url = new URL(request.url);
    const match = /^\/parts\/(C[1-9][0-9]{0,11})$/.exec(url.pathname);
    if (!match || url.search || request.method!=="GET" ||
        (request.headers.has("Origin") && request.headers.get("Origin")!==origin))
      return new Response("Invalid part request",{status:400});
    const cached=await caches.default.match(url.href);
    if(cached)return cached;
    const part=await lookup(match[1]);
    if(!part)return Response.json({error:"No catalog response"},{status:503,headers});
    const response=Response.json(part,{headers:{...headers,"Cache-Control":"public, max-age="+(part.jlc_detail?900:60)}});
    ctx.waitUntil(caches.default.put(url.href,response.clone()));
    return response;
  }
};
