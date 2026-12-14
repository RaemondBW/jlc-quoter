// This viewer receives data only. No engine, supplier calls or uploads.
async function openReview(){
 const embedded=document.getElementById("packed").textContent;
 const encoded=embedded||location.hash.slice(1);
 if(!/^[A-Za-z0-9_-]+$/.test(encoded))throw Error("Incomplete report");
 const raw=atob(encoded.replaceAll("-","+").replaceAll("_","/"));
 const bytes=Uint8Array.from(raw,c=>c.charCodeAt(0));
 const reader=new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip")).getReader();
 const chunks=[];
 let length=0;
 for(;;){
  const {done,value}=await reader.read();
  if(done)break;
  length+=value.length;
  if(length>64*1024*1024){await reader.cancel();throw Error("Oversized report")}
  chunks.push(value);
 }
 window.savedReport=JSON.parse(await new Blob(chunks).text());
 startViewer();
}
openReview().catch(()=>{
 document.getElementById("notice").textContent="Could not open this report. Ask for the original HTML file or the complete link and open it in a current browser.";
});

window.addEventListener("hashchange",()=>location.reload());
