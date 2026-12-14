"use strict";
(() => {
  const el = id => document.getElementById("or" + id);
  const put = (id, text) => { el(id).textContent = text; };
  const {summary, stages:t, ties, optima} = demo.ordered;
  const panel = summary.panels.primary;
  const best = panel.runs.find(r => r.k === 5);
  const cost = best.private_minimum;
  const saved = ties.minimum - cost;
  const pct = (100 * saved / ties.minimum).toLocaleString("ru-RU", {maximumFractionDigits:1});
  put("Union", ties.minimum);
  put("Best", cost);
  put("Saving", "Общий набор экономит " + saved + " строк (" + pct +
      "%) даже при самом выгодном объединении минимальных доказательств для отдельных пар.");
  put("TieBreak", "По исходному правилу получилась " + best.union + " строка. Затем мы проверили все " +
    ties.combinations + " способов объединить минимальные доказательства для отдельных пар. В " +
    ties.counts[0][1] + " случаях хватило " + ties.minimum + " строк, в остальных потребовалась " +
    ties.maximum + " строка. " + (optima.sets.length === 1 ? "У общего минимума единственный набор групп." : ""));
  const sent = new Set(t.opened);
  const groups = t.batches.map((name, i) => {
    if(i % 4 === 0) el("Map").append(document.createElement("span"));
    const tile = document.createElement("i");
    tile.title = name + " · строк " + t.prices[i] + " · исключено " + t.counts[i];
    el("Map").lastChild.append(tile);
    return tile;
  });
  let mask = 0;
  const buttons = t.extra.map((b, i) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = "+ " + t.prices[b];
    button.title = t.batches[b];
    button.setAttribute("aria-label", "+ " + t.prices[b] + " · " + t.batches[b]);
    button.addEventListener("click", () => { mask ^= 1 << i; render(); });
    el("Buttons").append(button);
    return button;
  });
  function render() {
    const {floor, cost:extra} = t.views[mask];
    const selected = new Set(t.extra.filter((_, i) => mask & (1 << i)));
    buttons.forEach((btn, i) => btn.setAttribute("aria-pressed", String(selected.has(t.extra[i]))));
    groups.forEach((tile, i) => {
      tile.className = selected.has(i) ? "added" : sent.has(i) ? "sent" : t.counts[i] ? "pending" : "";
    });
    const left = panel.nonempty - sent.size - selected.size;
    const legend = "57 предметов по 4 группы. Зелёные группы (" + sent.size +
      ") входят в доказательство. Красный контур отмечает закрытые группы (" + left + "). " +
      (selected.size ? "Красная заливка отмечает дополнение. " : "") + "В серых группах исключений нет.";
    put("Legend", legend);
    el("Map").setAttribute("aria-label", legend);
    put("Range", floor === cost ? cost + " строк" : floor + "–" + cost + " строк");
    put("Cost", "Всего открыто строк · " + cost + " + " + extra + " = " + (cost + extra));
    el("Verdict").className = "output " + (floor === cost ? "ink" : "alert");
    put("Verdict", floor === cost
      ? "Теперь доказан и минимум. Те же " + cost + " строк гарантируют порядок. Ещё " + extra + " нужны для проверки минимальности этого набора."
      : "Порядок доказан. Пока нельзя исключить, что хватило бы " + floor + " строк.");
  }
  render();

  best.order.flat().forEach(i => {
    const item = document.createElement("li");
    item.textContent = summary.models[i];
    el("Order").append(item);
  });
  t.claims.forEach(([i,j], n) => {
    el("Claim").add(new Option((n + 1) + ". Столбцы " + (i + 1) + " и " + (j + 1), n));
  });
  function compare() {
    const n = Number(el("Claim").value);
    const [i,j,target] = t.claims[n];
    put("Gap", summary.models[i] + " против " + summary.models[j]);
    put("Why", "Минимальный перевес в верных ответах до раскрытия групп и после него · " +
      t.before[n] + " → " + t.after[n] + ". " +
      (t.before[n] >= target ? "Порядок был известен по числу исключений." : "Только числа исключений было недостаточно."));
  }
  el("Claim").addEventListener("change", compare);
  compare();

  panel.runs.forEach(r => el("K").add(new Option(r.k,r.k)));
  el("K").value = "5";
  function showTrial() {
    const run = summary.panels[el("Panel").value].runs.find(r => r.k === Number(el("K").value));
    put("Separate",run.union);
    put("Greedy",run.greedy);
    put("Minimum",run.private_minimum);
    put("Low",run.shared_lower);
    put("Result",(run.saved ? "Экономия · " + run.saved + " строк." : "Общий набор не дал экономии.") +
      (run.greedy === run.private_minimum ? " Жадный алгоритм тоже нашёл минимум." :
        " Жадному алгоритму потребовалось больше строк. Разница составила " + (run.greedy-run.private_minimum) + "."));
  }
  ["Panel","K"].forEach(id => el(id).addEventListener("change",showTrial));
  showTrial();
})();
