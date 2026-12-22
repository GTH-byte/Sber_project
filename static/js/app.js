(() => {
  "use strict";

  const form = document.getElementById("search-form");
  const button = document.getElementById("b");
  const results = document.getElementById("o");
  const professionInput = document.getElementById("q");
  const regionSelect = document.getElementById("r");

  if (!form || !button || !results || !professionInput || !regionSelect) return;

  const number = (value) => {
    const n = Number(value);
    return Number.isFinite(n) ? n : 0;
  };

  const escapeHTML = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[char]);

  const formatMoney = (value) =>
    new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 }).format(number(value)) + " ₽";

  const formatCount = (value) =>
    new Intl.NumberFormat("ru-RU").format(number(value));

  const statCard = (label, value, note, accent = "") => `
    <article class="metric-card ${accent}">
      <span class="metric-label">${escapeHTML(label)}</span>
      <strong class="metric-value">${escapeHTML(value)}</strong>
      <span class="metric-note">${escapeHTML(note)}</span>
    </article>`;

  function renderSalary(stats) {
    const entries = Object.entries(stats || {});
    if (!entries.length) {
      return `<section class="panel salary-panel">
        <div class="panel-title-row"><div><div class="section-kicker">02 / ОПЛАТА</div><h2>Зарплатная картина</h2></div></div>
        <div class="empty-state">В выбранной выборке недостаточно данных для расчёта зарплаты.</div>
      </section>`;
    }

    const allValues = entries.flatMap(([, item]) => [number(item.мин), number(item.макс), number(item.медиана)]);
    const maxValue = Math.max(...allValues, 1);

    const cards = entries.map(([tax, item]) => {
      const medianWidth = Math.max(4, Math.min(100, number(item.медиана) / maxValue * 100));
      return `
        <article class="salary-card">
          <div class="salary-card-top">
            <span class="salary-tax">${escapeHTML(tax)}</span>
            <span class="salary-count">${formatCount(item.n)} ваканс.</span>
          </div>
          <div class="salary-main">${formatMoney(item.медиана)}</div>
          <div class="salary-caption">Медианная зарплата</div>
          <div class="salary-range"><span>${formatMoney(item.мин)}</span><span>${formatMoney(item.макс)}</span></div>
          <div class="range-track"><span style="width:${medianWidth}%"></span></div>
          <div class="salary-average">Средняя: <b>${formatMoney(item.среднее)}</b></div>
        </article>`;
    }).join("");

    return `<section class="panel salary-panel">
      <div class="panel-title-row">
        <div><div class="section-kicker">02 / ОПЛАТА</div><h2>Зарплатная картина</h2></div>
        <span class="panel-chip">РУБЛИ / МЕСЯЦ</span>
      </div>
      <div class="salary-grid">${cards}</div>
      <p class="fine-print">Зарплаты разделены по указанному работодателем налоговому статусу. В расчёт включены только подходящие значения.</p>
    </section>`;
  }

  function renderListBlock(title, items, className = "") {
    if (!Array.isArray(items) || !items.length) {
      return `<section class="panel list-panel ${className}">
        <div class="section-kicker">АНАЛИЗ ВАКАНСИЙ</div><h3>${escapeHTML(title)}</h3>
        <div class="empty-state compact">В выборке нет подтверждённых данных.</div>
      </section>`;
    }

    const max = Math.max(...items.map((item) => number(item[1])), 1);
    const rows = items.slice(0, 8).map(([name, count]) => {
      const width = Math.max(3, number(count) / max * 100);
      return `<div class="bar-item">
        <div class="bar-label"><span>${escapeHTML(name)}</span><b>${formatCount(count)}</b></div>
        <div class="bar-track"><span style="width:${width}%"></span></div>
      </div>`;
    }).join("");

    return `<section class="panel list-panel ${className}">
      <div class="section-kicker">АНАЛИЗ ВАКАНСИЙ</div>
      <h3>${escapeHTML(title)}</h3>
      <div class="bar-list">${rows}</div>
    </section>`;
  }

  function renderTips(tips) {
    if (!Array.isArray(tips) || !tips.length) return "";
    const items = tips.slice(0, 8).map((tip, index) => {
      const urls = Array.isArray(tip.urls) ? tip.urls.filter((url) => /^https?:\/\//i.test(url)) : [];
      const links = urls.length
        ? `<div class="tip-links">${urls.map((url, i) => `<a href="${escapeHTML(url)}" target="_blank" rel="noopener noreferrer">Источник ${i + 1} ↗</a>`).join("")}</div>`
        : "";
      return `<article class="tip-item">
        <span class="tip-number">${String(index + 1).padStart(2, "0")}</span>
        <div><p>${escapeHTML(tip.text)}</p>${links}</div>
      </article>`;
    }).join("");

    return `<section class="panel tips-panel">
      <div class="panel-title-row"><div><div class="section-kicker">04 / СЛЕДУЮЩИЙ ШАГ</div><h2>Как подготовиться</h2></div><span class="tip-spark">✳</span></div>
      <div class="tips-list">${items}</div>
    </section>`;
  }

  function renderVacancies(vacancies) {
    if (!Array.isArray(vacancies) || !vacancies.length) return "";
    const rows = vacancies.slice(0, 8).map((vacancy) => {
      const salaryParts = [number(vacancy.lo), number(vacancy.hi)].filter((v) => v > 0);
      const salary = salaryParts.length
        ? salaryParts.map(formatMoney).join(" — ")
        : "Зарплата не указана";
      const skills = Array.isArray(vacancy.skills) && vacancy.skills.length
        ? `<div class="vacancy-tags">${vacancy.skills.slice(0, 5).map((skill) => `<span>${escapeHTML(skill)}</span>`).join("")}</div>`
        : "";
      const title = vacancy.url && /^https?:\/\//i.test(vacancy.url)
        ? `<a href="${escapeHTML(vacancy.url)}" target="_blank" rel="noopener noreferrer">${escapeHTML(vacancy.title || "Вакансия")} ↗</a>`
        : escapeHTML(vacancy.title || "Вакансия");
      return `<article class="vacancy-item">
        <div class="vacancy-top"><h4>${title}</h4><span class="vacancy-salary">${escapeHTML(salary)}</span></div>
        <div class="vacancy-company">${escapeHTML(vacancy.company || "Работодатель не указан")}</div>
        <div class="vacancy-meta">
          <span>Опыт: ${vacancy.exp === null || vacancy.exp === undefined ? "не указан" : number(vacancy.exp) === 0 ? "не требуется" : `от ${escapeHTML(vacancy.exp)} лет`}</span>
          <span>Образование: ${escapeHTML(vacancy.edu || "не указано")}</span>
          <span>${escapeHTML(vacancy.schedule || "График не указан")}</span>
        </div>
        ${skills}
      </article>`;
    }).join("");

    return `<section class="panel vacancies-panel">
      <div class="panel-title-row"><div><div class="section-kicker">05 / ПЕРВОИСТОЧНИКИ</div><h2>Вакансии в выборке</h2></div><span class="panel-chip">ПОКАЗАНО ${Math.min(vacancies.length, 8)} ИЗ ${vacancies.length}</span></div>
      <div class="vacancy-list">${rows}</div>
    </section>`;
  }

  function renderResults(data, profession) {
    if (data.error) {
      results.innerHTML = `<div class="error-card"><span class="error-icon">!</span><div><h3>Не удалось выполнить анализ</h3><p>${escapeHTML(data.error)}</p></div></div>`;
      return;
    }

    const used = number(data.used);
    const paid = number(data.paid);
    const noexp = number(data.noexp);
    const unknownExp = number(data.expu);
    const mode = data.mode || "Источник данных не указан";

    results.innerHTML = `
      <div class="results-intro">
        <div><div class="section-kicker">РЕЗУЛЬТАТ АНАЛИЗА</div><h2>Профессия: <span>${escapeHTML(profession)}</span></h2></div>
        <span class="mode-label"><span class="mode-dot"></span>${escapeHTML(mode)}</span>
      </div>

      <section class="metrics-grid">
        ${statCard("Изучено вакансий", formatCount(used), `из ${formatCount(data.found)} найденных`, "metric-featured")}
        ${statCard("С указанием зарплаты", formatCount(paid), "вакансий")}
        ${statCard("Без опыта", formatCount(noexp), "подходящих вакансий")}
        ${statCard("Опыт не указан", formatCount(unknownExp), "вакансий")}
      </section>

      ${renderSalary(data.stats)}
      <div class="analysis-grid">
        ${renderListBlock("Что предстоит делать", data.lists?.["Что предстоит делать"], "tasks-panel")}
        ${renderListBlock("Частые навыки и требования", data.lists?.["Частые навыки и требования"], "skills-panel")}
        ${renderListBlock("Типы задач", data.lists?.["Типы задач (пайплайн)"], "tasks-types-panel")}
        ${renderListBlock("Образование", data.lists?.["Образование"], "education-panel")}
        ${renderListBlock("График", data.lists?.["График"], "schedule-panel")}
        ${renderListBlock("Формат работы", data.lists?.["Формат работы"], "format-panel")}
        ${renderListBlock("Занятость", data.lists?.["Занятость"], "employment-panel")}
      </div>
      ${renderTips(data.tips)}
      ${renderVacancies(data.vacancies)}
      <p class="results-disclaimer">Результаты описывают только найденную выборку вакансий. Они не гарантируют уровень зарплаты или трудоустройство.</p>
    `;
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();

    const profession = professionInput.value.trim();
    const region = regionSelect.value;
    if (!profession) {
      professionInput.focus();
      return;
    }

    button.disabled = true;
    button.classList.add("is-loading");
    button.querySelector("span:first-child").textContent = "Анализируем...";
    results.setAttribute("aria-busy", "true");
    results.innerHTML = `<div class="loading-card"><span class="loader"></span><div><b>Изучаем вакансии</b><p>Собираем данные и ищем повторяющиеся требования.</p></div></div>`;

    try {
      // app.py принимает GET /api?q=...&r=...
      const params = new URLSearchParams({ q: profession, r: region });
      const response = await fetch(`/api?${params.toString()}`, {
        method: "GET",
        headers: { "Accept": "application/json" }
      });

      if (!response.ok) throw new Error(`Ошибка сервера: ${response.status}`);
      const data = await response.json();
      renderResults(data, profession);
    } catch (error) {
      console.error(error);
      results.innerHTML = `<div class="error-card"><span class="error-icon">!</span><div><h3>Не удалось получить результаты</h3><p>${escapeHTML(error.message || "Проверь подключение к серверу и попробуй ещё раз.")}</p></div></div>`;
    } finally {
      button.disabled = false;
      button.classList.remove("is-loading");
      button.querySelector("span:first-child").textContent = "Проанализировать";
      results.setAttribute("aria-busy", "false");
    }
  });
})(); 
