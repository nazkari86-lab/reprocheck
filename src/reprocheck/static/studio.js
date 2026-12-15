"use strict";

const words = {
  en: {
    course:"Batch workspace", classic:"Classic view", edition:"RESEARCH WORKSPACE / 01",
    headline:"Follow the evidence.", intro:"Trace a reported result to its source rows. Review what the files support, what conflicts, and what still needs a person.",
    scopeTitle:"Scope of this review", scope:"Checks supplied files and declared settings. Scientific validity and unseen data remain outside the audit.",
    reviewTab:"Evidence review", labTab:"Research lab", inputs:"INPUT FILES", assemble:"Assemble a review",
    inputHelp:"Start with a report. Add the evidence available for the same experiment.",
    archive:"Project archive", archiveHelp:"Choose a project ZIP with reprocheck.json, or supply the report and files below.", report:"Report", required:"Required without ZIP", predictions:"Predictions", metrics:"Metrics", train:"Train split", test:"Test split", notebook:"Notebook",
    settings:"Review settings", labelColumn:"Label column", identity:"Identity columns, comma separated", average:"Classification averaging", positive:"Positive label",
    run:"Run evidence review", demo:"Open a worked example", privacy:"Files are processed by this server. Uploaded notebooks are inspected without running their code. Maximum 20 MB per file.",
    output:"REVIEW RECORD", emptyTitle:"Your evidence record", empty:"Run a review to see claim values, source lines, supporting files and open questions here.",
    labTools:"RESEARCH TOOLS", labTitle:"Investigate the assumptions", labIntro:"Run bounded checks on numeric class origins or uncertain item linkage.",
    classTitle:"Class origins", classHelp:"Check complete numeric vocabularies for a possible zero- or one-based offset. Candidates require confirmation from the class dictionary.",
    classFile:"CSV with item_id, reference and model columns", classes:"Number of classes", classRun:"Check class origins", imagenet:"View cached ImageNet example",
    linkTitle:"Linkage bounds", linkHelp:"Find the smallest and largest A minus B hit gap across shared assignments within each block. Empty label sets are excluded.",
    linkFile:"CSV with block, a, b, accepted", linkRun:"Calculate bounds", labLimit:"Lab uploads are limited to 24 MB. Linkage checks accept up to 2,000 rows and 32 per block.",
    footer:"Evidence stays tied to its source.", busy:"Review in progress…", loading:"Loading…", failure:"The request could not be completed.",
    review:"Evidence review", needs:"Needs review", passed:"Checks passed", verified:"Verified", supported:"Supported", mismatch:"Incorrect", no_evidence:"Unverified",
    claims:"Claim checks", incorrect:"Incorrect", unverified:"Unverified", verifiedCount:"Verified", supportedCount:"Supported",
    claimed:"Claimed", observed:"Observed", line:"Report line", recomputed:"Recomputed", reported:"Reported only",
    none:"No claims were extracted. Review the report format and metric wording.", actions:"Next actions",
    correct:"Correct the reported value after checking the source and metric settings.", supply:"Supply the missing evidence or clarify the metric and its context.",
    split:"Investigate overlapping identities before describing the test split as independent.", general:"Review the findings and confirm the experimental setup.",
    apply:"Apply example corrections and recheck", corrected:"Example claims corrected. The split overlap still needs review.",
    chain:"Evidence chain", artifacts:"Source files", graph:"Graph", nodes:"nodes", edges:"links", download:"Download audit JSON",
    trace:"Trace from source", omitted:"Not supplied", scopeRecord:"Scope and findings", align:"Prediction alignment", aligned:"Verified against the test rows", alignMismatch:"Prediction and test rows conflict", alignUnknown:"Alignment could not be established",
    overlap:"Exact split overlap", rows:"test rows", finding:"Finding", high:"High", medium:"Medium", low:"Low",
    classResult:"Class-origin results", cached:"Cached ImageNet example", cachedNote:"Cached audit output. The hypothetical offset follows complete numeric code origins. Confirm the class dictionary before changing labels.",
    classNote:"An offset is a hypothesis. Scores do not determine the mapping. Check the source class dictionary.",
    reference:"Reference origin", unknown:"Inconclusive", models:"Model columns", candidate:"Candidate", offset:"Offset", hits:"Hits before → after", rank:"Rank before → after",
    noCandidates:"No offset candidates were identified from complete vocabularies.",
    linkResult:"Linkage bounds", nominal:"Nominal gap", lower:"Lower bound", upper:"Upper bound", order:"Order", retained:"Retained rows",
    a_always_ahead:"A always ahead", b_always_ahead:"B always ahead", both_leads_possible:"Either can lead", always_tied:"Always tied", a_or_tie:"A or tie", b_or_tie:"B or tie",
    linkNote:"Bounds apply to shared within-block bijections. Intermediate integers may be unattainable.",
    proof:"Download certificate", error:"Could not complete the check", exact_split_overlap:"Train and test share identities.",
    normalized_split_overlap:"Additional overlap appears after normalization.", near_text_split_overlap:"Similar text occurs across splits.",
    claim_metric_mismatch:"A claim differs from the observed metric.", claim_without_evidence:"A claim lacks matching evidence.",
    prediction_alignment_mismatch:"Predictions conflict with the test rows.", prediction_alignment_inconclusive:"Prediction alignment remains inconclusive.",
    group_split_overlap:"Groups occur in both splits."
  },
  ru: {
    course:"Пакетная проверка", classic:"Классический вид", edition:"ИССЛЕДОВАТЕЛЬСКАЯ СРЕДА / 01",
    headline:"Проследите доказательства.", intro:"Свяжите результат из отчёта с исходными строками. Посмотрите, что подтверждается, где есть ошибки и что требует проверки человеком.",
    scopeTitle:"Границы проверки", scope:"Проверяются переданные файлы и настройки. Научная обоснованность и скрытые данные остаются за пределами аудита.",
    reviewTab:"Проверка данных", labTab:"Исследовательская лаборатория", inputs:"ИСХОДНЫЕ ФАЙЛЫ", assemble:"Подготовьте проверку",
    inputHelp:"Начните с отчёта. Добавьте доступные материалы того же эксперимента.",
    archive:"Архив проекта", archiveHelp:"Выберите ZIP с reprocheck.json или загрузите отчёт и файлы ниже.", report:"Отчёт", required:"Обязателен без ZIP", predictions:"Предсказания", metrics:"Метрики", train:"Обучающая выборка", test:"Тестовая выборка", notebook:"Ноутбук",
    settings:"Настройки проверки", labelColumn:"Столбец меток", identity:"Столбцы идентификаторов через запятую", average:"Усреднение классификации", positive:"Положительная метка",
    run:"Запустить проверку", demo:"Открыть пример", privacy:"Файлы обрабатывает этот сервер. Код ноутбука не запускается. Максимум 20 МБ на файл.",
    output:"РЕЗУЛЬТАТ ПРОВЕРКИ", emptyTitle:"Ваши доказательства", empty:"Запустите проверку, чтобы увидеть значения, строки отчёта, исходные файлы и открытые вопросы.",
    labTools:"ИССЛЕДОВАТЕЛЬСКИЕ ИНСТРУМЕНТЫ", labTitle:"Проверьте предположения", labIntro:"Проверьте нумерацию классов или неопределённое сопоставление объектов.",
    classTitle:"Нумерация классов", classHelp:"Проверка полных числовых словарей на возможный сдвиг между нумерацией с нуля и с единицы. Сверьте словарь классов.",
    classFile:"CSV с item_id, reference и столбцами моделей", classes:"Число классов", classRun:"Проверить классы", imagenet:"Пример ImageNet из кеша",
    linkTitle:"Границы сопоставления", linkHelp:"Найдите минимальную и максимальную разность попаданий A и B при общих перестановках внутри блока. Пустые метки исключаются.",
    linkFile:"CSV с block, a, b, accepted", linkRun:"Вычислить границы", labLimit:"До 24 МБ, 2 000 строк и 32 строк на блок.",
    footer:"Доказательства связаны с источником.", busy:"Идёт проверка…", loading:"Загрузка…", failure:"Не удалось выполнить запрос.",
    review:"Проверка данных", needs:"Нужна проверка", passed:"Проверки пройдены", verified:"Пересчитано", supported:"Подтверждено", mismatch:"Ошибка", no_evidence:"Нет доказательств",
    claims:"Проверка утверждений", incorrect:"Ошибки", unverified:"Без доказательств", verifiedCount:"Пересчитано", supportedCount:"Подтверждено",
    claimed:"Заявлено", observed:"Получено", line:"Строка отчёта", recomputed:"Пересчитано", reported:"Из готового отчёта",
    none:"Утверждения не найдены. Проверьте формат и формулировки метрик.", actions:"Следующие действия",
    correct:"Сверьте источник и настройки метрики, затем исправьте заявленное значение.", supply:"Добавьте недостающие данные или уточните метрику и условия.",
    split:"Проверьте общие идентификаторы перед выводом о независимости тестовой выборки.", general:"Изучите замечания и подтвердите условия эксперимента.",
    apply:"Исправить пример и проверить снова", corrected:"Утверждения примера исправлены. Пересечение выборок требует проверки.",
    chain:"Цепочка доказательств", artifacts:"Исходные файлы", graph:"Граф", nodes:"узлов", edges:"связей", download:"Скачать JSON аудита",
    trace:"Путь от источника", omitted:"Не предоставлено", scopeRecord:"Область проверки и замечания", align:"Сопоставление предсказаний", aligned:"Сверено с тестовыми строками", alignMismatch:"Предсказания расходятся с тестом", alignUnknown:"Сопоставление не установлено",
    overlap:"Точное пересечение", rows:"тестовых строк", finding:"Замечание", high:"Высокая", medium:"Средняя", low:"Низкая",
    classResult:"Результаты проверки классов", cached:"Пример ImageNet из кеша", cachedNote:"Сохранённый результат. Возможный сдвиг следует из полных числовых словарей. Сверьте исходный словарь классов перед изменением меток.",
    classNote:"Сдвиг остаётся гипотезой. Сопоставление выбирается без учёта точности. Проверьте исходный словарь классов.",
    reference:"Начало нумерации эталона", unknown:"Не определено", models:"Столбцы моделей", candidate:"Кандидат", offset:"Сдвиг", hits:"Попадания до → после", rank:"Место до → после",
    noCandidates:"Кандидатов сдвига по полным словарям не найдено.",
    linkResult:"Границы сопоставления", nominal:"Исходная разность", lower:"Нижняя граница", upper:"Верхняя граница", order:"Порядок", retained:"Учтено строк",
    a_always_ahead:"A всегда впереди", b_always_ahead:"B всегда впереди", both_leads_possible:"Оба могут лидировать", always_tied:"Всегда равны", a_or_tie:"A или ничья", b_or_tie:"B или ничья",
    linkNote:"Границы относятся к общим перестановкам внутри блоков. Промежуточные значения могут быть недостижимы.",
    proof:"Скачать сертификат", error:"Проверка не выполнена", exact_split_overlap:"Идентификаторы встречаются в обеих выборках.",
    normalized_split_overlap:"После нормализации найдено дополнительное пересечение.", near_text_split_overlap:"В выборках есть похожие тексты.",
    claim_metric_mismatch:"Утверждение расходится с вычисленной метрикой.", claim_without_evidence:"Для утверждения нет подходящих данных.",
    prediction_alignment_mismatch:"Предсказания расходятся с тестовыми строками.", prediction_alignment_inconclusive:"Сопоставление предсказаний не установлено.",
    group_split_overlap:"Группы встречаются в обеих выборках."
  }
};

const lang = document.documentElement.lang === "ru" ? "ru" : "en";
const t = key => words[lang][key] || key;
const $ = id => document.getElementById(id);
document.querySelectorAll("[data-i18n]").forEach(el => { el.textContent = t(el.dataset.i18n); });

function el(tag, content, cls) {
  const node = document.createElement(tag);
  if (content !== undefined && content !== null) node.textContent = String(content);
  if (cls) node.className = cls;
  return node;
}
function add(parent, ...children) { children.forEach(child => parent.append(child)); return parent; }
function section(title) {
  return add(el("div", null, "result-section"), el("h3", title));
}
function badge(label, good = false) { return el("span", label, good ? "badge good" : "badge"); }
function stat(value, label) { return add(el("div", null, "stat"), el("strong", value), el("small", label)); }
function download(data, filename) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], {type:"application/json"}));
  const a = el("a"); a.href = url; a.download = filename; a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
async function request(url, options = {}) {
  const response = await fetch(url, options);
  if (!response.ok) {
    let detail = "";
    try { const json = await response.json(); detail = typeof json.detail === "string" ? json.detail : ""; } catch (_) {}
    throw new Error(detail || t("failure"));
  }
  return response.json();
}
function selectTab(which, focus = false) {
  for (const name of ["review", "lab"]) {
    const selected = name === which;
    $(name + "-tab").setAttribute("aria-selected", String(selected));
    $(name + "-tab").tabIndex = selected ? 0 : -1;
    $(name + "-panel").hidden = !selected;
  }
  if (focus) $(which + "-tab").focus();
}
for (const name of ["review", "lab"]) {
  $(name + "-tab").addEventListener("click", () => selectTab(name));
  $(name + "-tab").addEventListener("keydown", event => {
    if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) {
      event.preventDefault();
      selectTab(event.key === "Home" ? "review" : event.key === "End" ? "lab" : name === "review" ? "lab" : "review", true);
    }
  });
}

function formatValue(value, kind) {
  if (value === null || value === undefined) return "—";
  return kind === "percentage" ? String(Number((value * 100).toFixed(2))) + "%" : String(Number(Number(value).toFixed(4)));
}
function renderAudit(data, example = false, corrected = false) {
  const root = $("result-content");
  root.replaceChildren();
  const head = add(el("div", null, "record-head"), el("h2", t("review")), badge(t(data.status === "passed" ? "passed" : "needs"), data.status === "passed"));
  root.append(head);
  const claims = data.claims || [];
  const count = status => claims.filter(c => c.status === status).length;
  root.append(add(el("div", null, "stats"), stat(count("verified"), t("verifiedCount")), stat(count("mismatch"), t("incorrect")), stat(count("no_evidence"), t("unverified"))));
  const graph = data.evidence_graph;
  const nodes = new Map((graph?.nodes || []).map(node => [node.id, node]));
  const incoming = new Map();
  for (const edge of graph?.edges || []) {
    if (!incoming.has(edge.target)) incoming.set(edge.target, []);
    incoming.get(edge.target).push(edge);
  }
  const checks = section(t("claims"));
  if (!claims.length) checks.append(el("p", t("none"), "muted"));
  for (const [index, check] of claims.entries()) {
    const c = check.claim;
    const row = el("article", null, "claim");
    row.append(add(el("div", null, "claim-head"), el("b", c.metric), badge(t(check.status), check.status === "verified")));
    row.append(el("p", c.raw_text));
    row.append(el("p", t("claimed") + " " + formatValue(c.value, check.display_kind) + "  ·  " + t("observed") + " " + formatValue(check.observed, check.display_kind), "values"));
    row.append(el("p", t("line") + " " + c.line + "  ·  " + (check.evidence_level ? t(check.evidence_level) : t("no_evidence")), "source"));
    const evidence = data.metric_evidence?.[c.metric];
    if (evidence) row.append(el("p", evidence.source + " · " + evidence.method, "source"));
    const links = incoming.get("claim:" + index) || [];
    const trace = el("details", null, "trace");
    trace.append(el("summary", t("trace")));
    for (const edge of links) {
      const node = nodes.get(edge.source);
      if (!node) continue;
      const upstream = (incoming.get(node.id) || []).map(e => nodes.get(e.source)?.label).filter(Boolean);
      trace.append(el("p", [...upstream, node.label, edge.relation, c.metric].join(" → "), "source"));
    }
    if (links.length) row.append(trace);
    checks.append(row);
  }
  root.append(checks);
  const scope = section(t("scopeRecord"));
  const roles = new Set((data.artifacts || []).map(item => item.role));
  const absent = ["predictions", "metrics", "train", "test", "notebook"].filter(role => !roles.has(role));
  if (absent.length) scope.append(el("p", t("omitted") + " · " + absent.map(t).join(", "), "source"));
  if (data.leakage) scope.append(el("p", t("overlap") + " · " + data.leakage.exact_overlap_test_rows + " / " + data.leakage.test_rows + " " + t("rows"), "values"));
  const alignment = data.parameters && data.parameters.prediction_alignment;
  if (alignment) {
    const label = alignment.status === "verified" ? "aligned" : alignment.status === "mismatch" ? "alignMismatch" : "alignUnknown";
    scope.append(el("p", t("align") + " · " + t(label), "values"));
  }
  if (alignment?.truth_conflicts) {
    scope.append(el("p", (lang === "ru" ? "Расхождения в метках по ID" : "Conflicting labels by ID") + " · " + alignment.truth_conflicts + " / " + alignment.uniquely_matched_rows, "values"));
  }
  if (!data.parameters?.positive_label && data.parameters?.average === "auto" && claims.some(c=>["precision","recall","f1"].includes(c.claim.metric))) {
    scope.append(el("p",lang === "ru" ? "Уточните усреднение. Без положительной метки auto использует macro. Для бинарной F1 укажите положительный класс." : "Confirm the averaging rule. Without a positive label, auto uses macro averaging. Specify the positive class for binary F1.", "finding"));
  }
  for (const finding of data.findings || []) {
    if (finding.code === "implicit_f1_average") continue;
    const row = el("div", null, "finding");
    row.append(el("b", t(finding.code) === finding.code ? t("finding") + " · " + finding.code : t(finding.code)));
    if (finding.line) row.append(el("p", t("line") + " " + finding.line, "source"));
    if (lang === "en" || t(finding.code) === finding.code) row.append(el("p", finding.message || ""));
    scope.append(row);
  }
  root.append(scope);
  const actions = section(t("actions"));
  if (count("mismatch")) actions.append(add(el("div", null, "action"), el("p", t("correct"))));
  if (count("no_evidence")) actions.append(add(el("div", null, "action"), el("p", t("supply"))));
  if (data.leakage && data.leakage.exact_overlap_test_rows) actions.append(add(el("div", null, "action"), el("p", t("split"))));
  if (!actions.querySelector(".action")) actions.append(el("p", t("general")));
  if (example && !corrected) {
    const button = el("button", t("apply"), "secondary"); button.type = "button";
    button.addEventListener("click", () => runDemo(true)); actions.append(button);
  }
  if (corrected) actions.append(el("p", t("corrected"), "source"));
  root.append(actions);
  const chain = section(t("chain"));
  if (data.evidence_graph) chain.append(el("p", t("graph") + " · " + data.evidence_graph.nodes.length + " " + t("nodes") + " / " + data.evidence_graph.edges.length + " " + t("edges"), "source"));
  chain.append(el("p", t("artifacts"), "muted"));
  for (const item of data.artifacts || []) {
    chain.append(add(el("div", null, "artifact"), el("b", item.role + " · " + item.filename), el("p", "SHA-256 " + item.sha256, "source")));
  }
  const save = el("button", t("download"), "secondary"); save.type = "button"; save.addEventListener("click", () => download(data, "reprocheck-audit.json"));
  chain.append(save); root.append(chain);
}
async function auditRequest(url, options, example, corrected) {
  const panel = $("results");
  panel.setAttribute("aria-busy", "true");
  $("result-content").replaceChildren(el("p", t("busy"), "muted"));
  try { renderAudit(await request(url, options), example, corrected); }
  catch (error) { $("result-content").replaceChildren(el("p", error.message || t("failure"), "error")); }
  finally { panel.setAttribute("aria-busy", "false"); }
}
function runDemo(corrected = false) {
  return auditRequest("/api/studio/demo?corrected=" + corrected, {method:"POST"}, true, corrected);
}
$("conflict").addEventListener("click", () => auditRequest("/api/studio/demo?conflict=true", {method:"POST"}, false, false));
$("demo").addEventListener("click", () => runDemo());
const auditForm = $("audit-form");
const archiveInput = auditForm.elements.namedItem("project_archive");
const reportInput = auditForm.elements.namedItem("report");
archiveInput.addEventListener("change", () => {
  const usingArchive = Boolean(archiveInput.files.length);
  reportInput.required = !usingArchive;
  for (const name of ["report", "predictions", "metrics", "train", "test", "notebook"]) {
    auditForm.elements.namedItem(name).disabled = usingArchive;
  }
});
async function runArchive(form) {
  const panel = $("results");
  panel.setAttribute("aria-busy", "true");
  $("result-content").replaceChildren(el("p", t("busy"), "muted"));
  try {
    const created = await request("/api/audit/jobs", {method:"POST", body:form});
    let snapshot = created;
    while (!["completed", "failed"].includes(snapshot.status)) {
      await new Promise(resolve => setTimeout(resolve, 700));
      snapshot = await request("/api/audit/jobs/" + encodeURIComponent(created.job_id));
    }
    if (snapshot.status === "failed") throw new Error(snapshot.error || t("failure"));
    renderAudit(snapshot.result);
  } catch (error) {
    $("result-content").replaceChildren(el("p", error.message || t("failure"), "error"));
  } finally { panel.setAttribute("aria-busy", "false"); }
}
auditForm.addEventListener("submit", event => {
  event.preventDefault();
  const form = new FormData(event.currentTarget);
  for (const [key, value] of [...form.entries()]) if (value instanceof File && !value.name) form.delete(key);
  if (archiveInput.files.length) {
    // A ZIP supplies its own manifest settings. Explicit form settings can override them.
    if (form.get("average") === "auto") form.delete("average");
    runArchive(form);
  } else {
    form.delete("project_archive");
    auditRequest("/api/audit", {method:"POST", body:form}, false, false);
  }
});

function renderClass(data, cached = false) {
  const target = $("class-result");
  target.replaceChildren(el("h4", t(cached ? "cached" : "classResult")));
  if (cached) target.append(el("p", t("cachedNote")));
  target.append(el("p", t("reference") + " · " + (data.reference_base ?? t("unknown")), "values"));
  if (data.rows !== undefined) target.append(el("p", data.rows + " · " + t("rows") + " / " + data.classes + " " + t("classes"), "source"));
  for (const candidate of data.candidates || []) {
    const model = (data.models || [])[candidate.index] || String(candidate.index);
    const item = el("div", null, "finding");
    item.append(el("b", t("candidate") + " · " + model));
    item.append(el("p", t("offset") + " " + (candidate.offset > 0 ? "+" : "") + candidate.offset, "values"));
    if (candidate.hits) item.append(el("p", t("hits") + " · " + candidate.hits.join(" → ")));
    if (candidate.rank) item.append(el("p", t("rank") + " · " + candidate.rank.join(" → ")));
    target.append(item);
  }
  if (!(data.candidates || []).length) target.append(el("p", t("noCandidates")));
  target.append(el("p", t("classNote"), "source"));
  if (data.sha256) target.append(el("p", "SHA-256 " + data.sha256, "source"));
}
function renderLink(data) {
  const target = $("link-result");
  target.replaceChildren(el("h4", t("linkResult")));
  for (const [label, value] of [["nominal", data.nominal_gap], ["lower", data.min_gap], ["upper", data.max_gap], ["retained", data.retained], ["order", t(data.order)]]) {
    target.append(el("p", t(label) + " · " + value, "values"));
  }
  target.append(el("p", t("linkNote"), "source"));
  if (data.sha256) target.append(el("p", "SHA-256 " + data.sha256, "source"));
  if (data.certificate) {
    const save = el("button", t("proof"), "secondary"); save.type = "button";
    save.addEventListener("click", () => download(data.certificate, "reprocheck-link-certificate.json"));
    target.append(save);
  }
}
function labForm(id, target, url, render) {
  $(id).addEventListener("submit", async event => {
    event.preventDefault();
    const panel = $(target);
    panel.replaceChildren(el("p", t("loading"), "muted"));
    try { render(await request(url, {method:"POST", body:new FormData(event.currentTarget)})); }
    catch (error) { panel.replaceChildren(el("p", t("error") + " · " + error.message, "error")); }
  });
}
labForm("class-form", "class-result", "/api/studio/class-audit", data => renderClass(data));
labForm("link-form", "link-result", "/api/studio/link-bounds", renderLink);
$("imagenet").addEventListener("click", async () => {
  const target = $("class-result");
  target.replaceChildren(el("p", t("loading"), "muted"));
  try { renderClass(await request("/static/imagenet.json"), true); }
  catch (error) { target.replaceChildren(el("p", t("error") + " · " + error.message, "error")); }
});
