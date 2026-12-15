"use strict";
const t = JSON.parse(document.getElementById("copy").textContent);
const form = document.getElementById("triage-form");
const demo = document.getElementById("demo");
const exportButton = document.getElementById("export");
const notice = document.getElementById("notice");
const tbody = document.getElementById("rows");
const table = document.getElementById("table-wrap");
let current = [];
function show(rows, sample) {
  current = rows;
  tbody.replaceChildren();
  for (const row of rows) {
    const tr = document.createElement("tr");
    for (const value of [row.filename, t[row.integrity], t[row.status], row.claims ?? "—", row.findings ?? "—"]) {
      const td = document.createElement("td");
      td.textContent = String(value);
      tr.append(td);
    }
    tr.children[1].className = row.integrity === "valid" ? "good" : "bad";
    tr.children[2].className = row.status === "passed" ? "good" : "bad";
    tbody.append(tr);
  }
  table.hidden = rows.length === 0;
  exportButton.disabled = rows.length === 0;
  notice.textContent = sample ? t.sample : t.done;
}
async function review(url, options, sample) {
  demo.disabled = true;
  form.querySelector("button").disabled = true;
  notice.textContent = t.busy;
  try {
    const response = await fetch(url, options);
    if (!response.ok) throw new Error("request failed");
    const data = await response.json();
    show(data.rows, sample);
  } catch {
    current = [];
    tbody.replaceChildren();
    table.hidden = true;
    exportButton.disabled = true;
    notice.textContent = t.error;
  } finally {
    demo.disabled = false;
    form.querySelector("button").disabled = false;
  }
}
form.addEventListener("submit", event => {
  event.preventDefault();
  const files = document.getElementById("files").files;
  if (!files.length) { notice.textContent = t.select; return; }
  if (files.length > 20 || Array.from(files).some(file => file.size > 4 * 1024 * 1024)) {
    notice.textContent = t.error;
    return;
  }
  review("/course/api/triage", {method: "POST", body: new FormData(form)}, false);
});
demo.addEventListener("click", () => review("/course/api/demo", {}, true));
function csvCell(value) {
  let text = String(value ?? "");
  if (/^[\s]*[=+@\-]/.test(text)) text = "'" + text;
  return '"' + text.replaceAll('"', '""') + '"';
}
exportButton.addEventListener("click", () => {
  const lines = [["filename", "integrity", "status", "claims", "findings", "certificate_sha256"]];
  for (const row of current) lines.push([row.filename, row.integrity, row.status, row.claims, row.findings, row.certificate_sha256]);
  const blob = new Blob([lines.map(line => line.map(csvCell).join(",")).join("\r\n")], {type: "text/csv;charset=utf-8"});
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "reprocheck-course.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
