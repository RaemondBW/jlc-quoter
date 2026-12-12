import test from "node:test";
import assert from "node:assert/strict";
import worker, {lookup} from "../worker/index.mjs";

test("worker only accepts part paths, exact matches and fixed upstreams", async t=>{
  const request=path=>new Request("https://parts.example"+path);
  for(const path of ["/parts/C123?name=board","/parts/example.com","/parts/C1/other"]){
    assert.equal((await worker.fetch(request(path))).status,400);
  }
  t.mock.method(globalThis,"fetch",async url=>{
    const host=new URL(url).hostname;
    if(host==="jlcsearch.tscircuit.com")return Response.json({components:[
      {lcsc:1234,is_basic:true},{lcsc:123,is_preferred:true}
    ]});
    if(host==="cart.jlcpcb.com")return Response.json({data:{componentCode:"C123",
      stockCount:0,lossNumber:5,leastNumber:20,componentProductType:2,xrayFlag:true,
      prices:[{startNumber:10,productPrice:1},{startNumber:1,productPrice:2}]}});
    if(host==="wmsc.lcsc.com")return Response.json({result:{productCode:"C1234",minBuyNumber:99}});
    throw Error("Unexpected request");
  });
  const info=await lookup("C123");
  assert.equal(info.type,"preferred");
  assert.equal(info.moq,1);
  assert.deepEqual(info.jlc_ladder,[[1,2],[10,1]]);
  assert.equal(info.jlc_stock,0);
  assert.equal(info.jlc_loss,5);
  assert.equal(info.jlc_least,20);
  assert.ok(info.std_only&&info.xray);
  assert.equal(await lookup("C888"),null);
});
