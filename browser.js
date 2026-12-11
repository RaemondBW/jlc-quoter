// The Pages build uses a dedicated worker. No quote data goes to an HTTP endpoint.
const worker = new Worker("engine-worker.js");
const requests = new Map();
let serial = 0;
function loading(busy) {
  document.querySelector("main").inert = busy;
  document.getElementById("project").textContent = busy ? "Loading the in-browser pricing engine…" : "Example board · Manual inputs";
}
loading(true);
window.browserQuote = (method, data) => new Promise((resolve, reject) => {
  const id = ++serial;
  requests.set(id, {resolve, reject, method});
  worker.postMessage({id, method, data});
});
worker.onmessage = ({data: {id, result, error}}) => {
  const task = requests.get(id);
  requests.delete(id);
  if (task.method === "schema") loading(false);
  if (error) task.reject(Error(error));
  else task.resolve(result);
};
worker.onerror = event => {
  loading(false);
  for (const task of requests.values()) task.reject(Error(event.message || "Cannot load pricing engine. Reload this page."));
  requests.clear();
};
