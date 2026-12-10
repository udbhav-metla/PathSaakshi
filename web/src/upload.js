import "@fontsource-variable/fraunces/full.css";
import "@fontsource-variable/instrument-sans";
import "@fontsource-variable/jetbrains-mono";
import "./style.css";

const $ = s => document.querySelector(s);
const file = $("#file"), go = $("#go"), status = $("#status"), drop = $("#drop");

const choose = f => {
  if (!f) return;
  const dt = new DataTransfer(); dt.items.add(f); file.files = dt.files;
  $("#file-name").textContent = `${f.name} · ${(f.size / 2 ** 20).toFixed(1)} MB`;
  go.disabled = !/\.zip$/i.test(f.name);
  status.textContent = go.disabled ? "That is not a .zip file." : "";
};
file.addEventListener("change", () => choose(file.files[0]));
["dragover", "dragleave", "drop"].forEach(t => drop.addEventListener(t, e => {
  e.preventDefault(); drop.classList.toggle("over", t === "dragover");
  if (t === "drop") choose(e.dataTransfer.files[0]);
}));

$("#up-form").addEventListener("submit", e => { e.preventDefault(); if (file.files[0]) send(file.files[0]); });
$("#demo").addEventListener("click", async () => {
  status.textContent = "Fetching the demo package";
  const r = await fetch("/demo-package.zip");
  if (r.ok) send(await r.blob()); else status.textContent = "The demo package is missing from this server.";
});

function send(f) {
  go.disabled = $("#demo").disabled = true;
  // XMLHttpRequest, not fetch: it reports upload progress
  const x = new XMLHttpRequest();
  x.open("POST", "/api/upload");
  x.upload.onprogress = ev => { status.textContent = `Uploading ${Math.round(100 * ev.loaded / ev.total)}%`; };
  x.upload.onload = () => { status.textContent = "Reading every document and running the checks. A full package takes about a minute."; };
  x.onload = () => {
    let r = {}; try { r = JSON.parse(x.responseText); } catch { /* not JSON: a proxy error page */ }
    if (x.status === 200 && r.job) { status.textContent = `${r.findings} observations. Opening the review.`; location.href = `/?job=${r.job}`; }
    else { status.textContent = r.error ? `Could not review it: ${r.error}.` : `The server answered ${x.status}. Try again.`; reset(); }
  };
  x.onerror = () => { status.textContent = "The upload failed. Check the connection and try again."; reset(); };
  x.send(f);
}
const reset = () => { go.disabled = !file.files[0]; $("#demo").disabled = false; };
