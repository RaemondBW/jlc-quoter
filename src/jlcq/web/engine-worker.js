importScripts("runtime/pyodide.js");
const engine = (async () => {
  const [py, archive] = await Promise.all([
    loadPyodide({indexURL: new URL("runtime/", self.location.href).href}),
    fetch("engine.zip").then(response => {
      if (!response.ok) throw Error("Pricing engine download failed");
      return response.arrayBuffer();
    })
  ]);
  py.unpackArchive(archive, "zip");
  py.runPython("from browser_engine import call");
  return py.globals.get("call");
})();
self.onmessage = async ({data: {id, method, data}}) => {
  try {
    const call = await engine;
    const result = JSON.parse(call(method, JSON.stringify(data)));
    self.postMessage({id, result});
  } catch (err) {
    self.postMessage({id, error: String(err.message || err).trim().split("\n").pop()});
  }
};
