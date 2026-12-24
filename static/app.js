const state = { chart: JSON.parse(localStorage.getItem("astroChart") || "null"), userId: localStorage.getItem("astroUserId") || crypto.randomUUID(), subscription: JSON.parse(localStorage.getItem("astroSubscription") || "null") };
localStorage.setItem("astroUserId", state.userId);
const $ = (selector) => document.querySelector(selector);
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;" }[char]));
const telegram = window.Telegram?.WebApp;
const telegramUserId = telegram?.initDataUnsafe?.user?.id ? String(telegram.initDataUnsafe.user.id) : null;
if (telegramUserId && state.chart?.userId && state.chart.userId !== telegramUserId) {
  state.chart = null; state.subscription = null;
  localStorage.removeItem('astroChart'); localStorage.removeItem('astroSubscription');
}
if (telegramUserId) { state.userId = telegramUserId; localStorage.setItem('astroUserId', state.userId); }
const rawInviteParam = new URLSearchParams(location.search).get('invite') || telegram?.initDataUnsafe?.start_param || new URLSearchParams(location.search).get('tgWebAppStartParam') || new URLSearchParams(location.search).get('startapp') || '';
let inviteToken = /^[A-Za-z0-9_-]{10,100}$/.test(rawInviteParam) ? rawInviteParam : /^compat_([A-Za-z0-9_-]{10,100})$/.exec(rawInviteParam)?.[1] || null;
telegram?.ready();
telegram?.expand();
telegram?.setHeaderColor?.('#08251d');
telegram?.setBackgroundColor?.('#08251d');
const telegramName = telegram?.initDataUnsafe?.user?.first_name;
$("#home-greeting").textContent = telegramName ? `Привет, ${telegramName}!` : "Привет!";
if (telegram?.initData) {
  apiFetch("/api/access").then((response) => response.json()).then((access) => {
    if (access.subscription) {
      state.subscription = access.subscription;
      localStorage.setItem("astroSubscription", JSON.stringify(state.subscription));
      if (state.chart) renderProfile();
    }
  }).catch(() => {});
}

document.querySelectorAll(".bottom-nav button").forEach((button) => button.addEventListener("click", () => button.dataset.view === "explore" ? toggleExplore() : showView(button.dataset.view)));
document.querySelectorAll("[data-open]").forEach((button) => button.addEventListener("click", () => {
  $("#explore-sheet").classList.add("hidden");
  if (button.dataset.open === "compatibility") { showView("profile"); requestAnimationFrame(() => $("#compat-date")?.scrollIntoView({behavior:"smooth", block:"center"})); }
  else showView(button.dataset.open);
}));
$("#explore-close").addEventListener("click", () => $("#explore-sheet").classList.add("hidden"));
$("#explore-sheet").addEventListener("click", (event) => { if (event.target.id === "explore-sheet") toggleExplore(); });
$("#hero-chart-button").addEventListener("click", () => { if (state.chart) showView("chart"); else $("#form-card").scrollIntoView({behavior:"smooth", block:"start"}); });
$("#profile-button").addEventListener("click", () => showView("profile"));
$("#daily-card").addEventListener("click", () => showView("daily"));
const birthForm = $("#birth-form");
birthForm.elements.placeName.addEventListener("input", () => { birthForm.elements.latitude.value = ""; birthForm.elements.longitude.value = ""; $("#city-results").replaceChildren(); });
birthForm.elements.birthTime.addEventListener("input", () => { $("#birth-fold-label").classList.add("hidden"); birthForm.elements.birthFold.value = ""; });
async function searchBirthCity() {
  const query = birthForm.elements.placeName.value.trim();
  const target = $("#city-results");
  if (query.length < 2) { target.textContent = "Введите название города."; return false; }
  const button = $("#search-city"); button.disabled = true; target.textContent = "Ищем город…";
  try {
    const response = await apiFetch("/api/geocode", {method:"POST", body:JSON.stringify({query})});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Не удалось найти город");
    if (!data.results.length) { target.textContent = "Город не найден. Уточните название или страну."; return false; }
    target.innerHTML = `<p>Выберите место рождения:</p>${data.results.map((item,index) => `<button type="button" class="city-result" data-city-index="${index}">${escapeHtml(item.name)}<small>${escapeHtml(item.timezone)}</small></button>`).join("")}`;
    target.querySelectorAll("[data-city-index]").forEach(option => option.addEventListener("click", () => {
      const selected = data.results[Number(option.dataset.cityIndex)];
      birthForm.elements.placeName.value = selected.name;
      birthForm.elements.latitude.value = selected.latitude;
      birthForm.elements.longitude.value = selected.longitude;
      target.textContent = `Выбрано: ${selected.name} · ${selected.timezone}`;
    }));
    return true;
  } catch (error) { target.textContent = error.message; return false; }
  finally { button.disabled = false; }
}
$("#search-city").addEventListener("click", searchBirthCity);
$("#birth-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.currentTarget.querySelector('button[type="submit"]');
  const payload = Object.fromEntries(new FormData(event.currentTarget).entries());
  if (payload.birthTime && !payload.latitude) { await searchBirthCity(); return; }
  payload.userId = state.userId;
  button.disabled = true; button.innerHTML = "Считаем карту <span>✦</span>";
  try {
    const response = await apiFetch("/api/calculate", { method: "POST", body: JSON.stringify(payload) });
    if (!response.ok) throw new Error((await response.json()).error || "Не удалось выполнить расчёт");
    state.chart = await response.json();
    if (state.chart.subscription) {
      state.subscription = state.chart.subscription;
      localStorage.setItem("astroSubscription", JSON.stringify(state.subscription));
    }
    if (state.chart.userId) {
      state.userId = state.chart.userId;
      localStorage.setItem("astroUserId", state.userId);
    }
    localStorage.setItem("astroChart", JSON.stringify(state.chart));
    await track("chart_created"); renderChart(); showView(inviteToken ? "invite" : "chart");
  } catch (error) { if (error.message.includes("неоднозначно")) $("#birth-fold-label").classList.remove("hidden"); alert(error.message); } finally { button.disabled = false; button.innerHTML = "Построить карту <span>→</span>"; }
});

function showView(view) {
  if (view !== 'profile' && invitationRefreshTimer) { clearInterval(invitationRefreshTimer); invitationRefreshTimer = null; }
  $("#explore-sheet").classList.add("hidden");
  document.querySelectorAll(".view").forEach((item) => item.classList.add("hidden"));
  $(`#view-${view}`).classList.remove("hidden");
  document.querySelectorAll(".bottom-nav button").forEach((button) => button.classList.toggle("active", button.dataset.view === view || (button.dataset.view === "explore" && ["chart","numbers","destiny","tarot","journal"].includes(view))));
  if (view === "daily") renderDaily(); if (view === "chart") { renderChart(); renderElements(); } if (view === "numbers") renderNumbers(); if (view === "destiny") renderDestiny(); if (view === "lunar") renderLunar(); if (view === "journal") renderJournal(); if (view === "tarot") renderTarot(); if (view === "profile") renderProfile(); if (view === "invite") renderInvite();
  window.scrollTo({top: 0, behavior: "auto"});
}

function toggleExplore() { $("#explore-sheet").classList.toggle("hidden"); }
function addSectionBack(target) { const heading=target.querySelector('.result-header'); if (!heading) return; heading.insertAdjacentHTML('afterbegin','<button type="button" class="section-back" aria-label="На главную">←</button>'); heading.querySelector('.section-back').addEventListener('click', () => showView('home')); }
function signIn(sign) { return ({Овен:'Овне',Телец:'Тельце',Близнецы:'Близнецах',Рак:'Раке',Лев:'Льве',Дева:'Деве',Весы:'Весах',Скорпион:'Скорпионе',Стрелец:'Стрельце',Козерог:'Козероге',Водолей:'Водолее',Рыбы:'Рыбах'})[sign] || sign; }
function renderInvite() {
  const target = $('#view-invite');
  const birthDate = state.chart?.birthDate || '';
  target.innerHTML = `<div class="result-header"><p class="eyebrow">ПРИГЛАШЕНИЕ</p><h2>Совместимость пары</h2><p>Сравнение по датам рождения с вашего согласия</p></div><div class="card invite-card"><h3 id="invite-heading">Загружаем приглашение…</h3><p>Вы можете согласиться на сравнение или отказаться. Для сравнения нужна только дата рождения; полную натальную карту строить не требуется.</p><form id="invite-form" hidden><label>Ваша дата рождения<input id="invite-date" type="date" value="${escapeHtml(birthDate)}" required></label><label class="invite-consent"><input id="invite-consent" type="checkbox" required><span>Согласен(на) передать результат сравнения пригласившему человеку</span></label><button class="primary-button" type="submit">Согласиться и сравнить →</button></form><button class="secondary-button invite-decline" id="decline-invite" type="button" hidden>Отказаться</button><div id="invite-result" role="status" aria-live="polite"></div></div>`;
  addSectionBack(target);
  if (!inviteToken) { $('#invite-form').hidden = true; $('#invite-result').textContent = 'Ссылка на приглашение не найдена. Откройте её заново из сообщения.'; return; }
  if (!telegram?.initData) { $('#invite-heading').textContent = 'Откройте приглашение в Telegram'; $('#invite-result').innerHTML = `<p>Для подтверждения сначала перейдите в бот.</p><a class="secondary-button invite-open" href="https://t.me/astrologNm_bot?start=compat_${inviteToken}">Открыть бота</a>`; return; }
  apiFetch('/api/invitations/open', {method:'POST', body:JSON.stringify({token:inviteToken})}).then(async response => {
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Приглашение недоступно.');
    if (!$('#view-invite').classList.contains('hidden')) {
      $('#invite-heading').textContent = `${data.senderName} приглашает вас сравнить совместимость`;
      if (data.status === 'accepted') { $('#invite-result').textContent = `Приглашение принято. Совместимость: ${data.result.score}%. ${data.result.summary}`; return; }
      if (data.status === 'declined') { $('#invite-result').textContent = 'Вы отказались от этого приглашения.'; return; }
      $('#invite-form').hidden = false; $('#decline-invite').hidden = false;
    }
  }).catch(error => { if ($('#invite-result')) { $('#invite-heading').textContent = 'Не удалось открыть приглашение'; $('#invite-result').textContent = error.message; } });
  $('#decline-invite').addEventListener('click', async () => {
    const button = $('#decline-invite'); button.disabled = true;
    try { const response = await apiFetch('/api/invitations/decline', {method:'POST', body:JSON.stringify({token:inviteToken})}); const data=await response.json(); if (!response.ok) throw new Error(data.error || 'Не удалось отказаться.'); $('#invite-form').hidden = true; button.hidden = true; $('#invite-result').textContent = 'Вы отказались. Отправитель увидит этот статус в своём профиле.'; }
    catch(error) { $('#invite-result').textContent = error.message; button.disabled = false; }
  });
  $('#invite-form').addEventListener('submit', async event => {
    event.preventDefault();
    const button = event.currentTarget.querySelector('button');
    button.disabled = true; $('#invite-result').textContent = 'Сравниваем карты…';
    try {
      const response = await apiFetch('/api/invitations/accept', {method:'POST', body:JSON.stringify({token:inviteToken, birthDate:$('#invite-date').value, consent:$('#invite-consent').checked})});
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || 'Не удалось принять приглашение.');
      $('#invite-form').hidden = true; $('#decline-invite').hidden = true;
      $('#invite-result').innerHTML = `<div class="compat-result"><strong>${escapeHtml(data.score)}%</strong><p>${escapeHtml(data.summary)}</p><small>${escapeHtml(data.disclaimer)}</small><p>Результат сохранён и доступен человеку, который отправил приглашение.</p><button class="secondary-button" type="button" id="invite-home">На главную</button></div>`;
      $('#invite-home').addEventListener('click', () => showView('home'));
    } catch (error) { $('#invite-result').textContent = error.message; button.disabled = false; }
  });
}

function renderElements() {
  if (!state.chart?.planets?.length) return;
  const groups = {Огонь:['Овен','Лев','Стрелец'], Земля:['Телец','Дева','Козерог'], Воздух:['Близнецы','Весы','Водолей'], Вода:['Рак','Скорпион','Рыбы']};
  const rows = Object.entries(groups).map(([element, signs]) => `<div class="element-row"><span>${element}</span><strong>${state.chart.planets.filter(planet => signs.includes(planet.sign)).length}</strong></div>`).join('');
  const strongest = Object.entries(groups).sort((a,b) => state.chart.planets.filter(p => b[1].includes(p.sign)).length - state.chart.planets.filter(p => a[1].includes(p.sign)).length)[0][0];
  const archetypes = {Огонь:'Инициатор', Земля:'Созидатель', Воздух:'Исследователь', Вода:'Хранитель'};
  $('#view-chart').insertAdjacentHTML('beforeend', `<div class="card"><div class="section-heading"><span class="step">СТИХИИ</span><h2>Баланс карты</h2></div>${rows}<p>Ведущий архетип: <strong>${archetypes[strongest]}</strong></p><p class="hint">Каждая планета учитывается один раз. Это символическая модель.</p></div>`);
}

let lunarDate = new Date().toLocaleDateString('sv-SE');
async function renderLunar() {
  const target = $('#view-lunar');
  target.innerHTML = `<div class="result-header"><p class="eyebrow">ЛУННЫЙ КАЛЕНДАРЬ</p><h2>Лунный календарь</h2><p>Влияние Луны на твой ритм</p></div><div class="card lunar-panel">Загружаем данные…</div><div class="disclaimer">Вся информация носит развлекательный характер и не является профессиональной консультацией.</div>`;
  addSectionBack(target);
  try {
    const response = await fetch(`/api/lunar?date=${encodeURIComponent(lunarDate)}`);
    if (!response.ok) throw new Error('Не удалось получить лунные данные');
    const data = await response.json();
    target.querySelector('.lunar-panel').innerHTML = `<div class="lunar-scene"><div class="lunar-moon ${/Растущ|Первая/.test(data.phase) ? 'waxing' : 'waning'}" style="--moon-light:${Number(data.illumination) / 100}" aria-hidden="true"></div></div><div class="lunar-date"><button type="button" data-shift="-1" aria-label="Предыдущий день">←</button><strong>${escapeHtml(new Date(lunarDate + 'T12:00:00').toLocaleDateString('ru-RU', {day:'numeric', month:'long', year:'numeric'}))}</strong><button type="button" data-shift="1" aria-label="Следующий день">→</button></div><div class="lunar-period"><div class="lunar-phase-icon">☾</div><div><h3>${escapeHtml(data.phase)}</h3><p>${escapeHtml(data.lunarDay)}-й лунный день · Луна в ${escapeHtml(signIn(data.moonSign))}</p><p>Освещённость около ${escapeHtml(data.illumination)}% · ${escapeHtml(data.moonDegree)}°</p></div></div><div class="lunar-advice"><div class="lunar-good"><h3>✓ Благоприятно</h3><p>${escapeHtml(data.reflection)}</p><p>${escapeHtml(data.dayPrompt)}</p></div><div class="lunar-caution"><h3>× Не рекомендуется</h3><p>Принимать важные решения только на основании фазы Луны.</p></div></div><small>Положение рассчитано на ${escapeHtml(data.calculationTime)}. Фаза и освещённость приблизительные.</small>`;
    target.querySelectorAll('[data-shift]').forEach(button => button.addEventListener('click', () => {
      const date = new Date(lunarDate + 'T12:00:00');
      date.setDate(date.getDate() + Number(button.dataset.shift));
      lunarDate = date.toLocaleDateString('sv-SE');
      renderLunar();
    }));
    target.insertAdjacentHTML('beforeend', `<div class="card" id="sky-overview">Загружаем события года…</div>`);
    renderSkyOverview();
  } catch (error) { target.querySelector('.lunar-panel').textContent = error.message; }
}

async function renderSkyOverview() {
  const target = $('#sky-overview');
  try {
    const birthDate = state.chart?.birthDate || '';
    const response = await fetch(`/api/sky-overview?start=${encodeURIComponent(lunarDate)}&birthDate=${encodeURIComponent(birthDate)}`);
    if (!response.ok) throw new Error('События временно недоступны');
    const data = await response.json();
    const events = data.lunarEvents.slice(0, 8).map(item => `<li>${escapeHtml(item.date)} · ${escapeHtml(item.kind)}${item.natalSector ? ` · сектор ${escapeHtml(item.natalSector)}` : ''}</li>`).join('');
    const retro = data.retrograde.flatMap(item => item.periods.slice(0, 2).map(period => `<li>${escapeHtml(item.planet)}: ${escapeHtml(period.from)} — ${escapeHtml(period.to)}</li>`)).join('');
    const eclipses = data.eclipses.map(item => `<li>${escapeHtml(item.atUtc)} · ${escapeHtml(item.kind)}${item.natalSector ? ` · сектор ${escapeHtml(item.natalSector)}` : ''}</li>`).join('');
    const planets = data.solarReturn ? Object.entries(data.solarReturn.planets).map(([name, value]) => `${escapeHtml(name)} ${escapeHtml(value)}°`).join(' · ') : '';
    target.innerHTML = `<h2>События ближайшего года</h2><h3>Лунные события</h3><ul>${events}</ul>${birthDate ? '<p class="hint">Секторы условные, относительно Солнца рождения.</p>' : ''}<h3>Затмения</h3><ul>${eclipses}</ul><p class="hint">Указаны глобальные события; видимость зависит от места.</p><h3>Ретроградные периоды</h3><ul>${retro}</ul>${data.solarReturn ? `<h3>Возвращения</h3><p>Соляр: ${escapeHtml(data.solarReturn.atUtc)}<br>Лунное возвращение: ${escapeHtml(data.lunarReturn.atUtc)}</p><p>${planets}</p><p class="hint">${escapeHtml(data.returnNote)}</p>` : ''}`;
    target.insertAdjacentHTML('beforeend', '<h3>Дни для отдыха, общения и начинаний</h3><label>Показать<select id="event-topic"><option value="all">Все</option><option value="отдых">Отдых</option><option value="общение">Общение</option><option value="начинания">Начинания</option></select></label><div id="event-days"></div>');
    const eventResponse = await fetch('/api/events?start=' + encodeURIComponent(lunarDate));
    const calendar = await eventResponse.json();
    const showDays = () => { const filter = $('#event-topic').value; $('#event-days').innerHTML = calendar.days.filter(day => filter === 'all' || day.topic === filter).map(day => '<article class="journal-entry"><strong>' + escapeHtml(day.date) + ' · ' + escapeHtml(day.topic) + '</strong><p>' + escapeHtml(day.text) + '</p><small>Основа: ' + escapeHtml(day.basis) + '</small></article>').join(''); };
    $('#event-topic').addEventListener('change', showDays); showDays();
  } catch (error) { target.textContent = error.message; }
}

async function renderJournal() {
  const target = $('#view-journal');
  target.innerHTML = `<div class="result-header"><p class="eyebrow">ДНЕВНИК</p><h2>Сны и настроение</h2><p>Замечайте свои состояния рядом с фазами Луны</p></div><form id="journal-form" class="card"><label>Настроение<select name="mood"><option value="">Выберите</option><option>Спокойствие</option><option>Радость</option><option>Тревога</option><option>Усталость</option><option>Вдохновение</option></select></label><label>Сон<textarea name="dream" rows="3" maxlength="2000"></textarea></label><label>Мысль дня<textarea name="reflection" rows="3" maxlength="2000"></textarea></label><button class="primary-button">Сохранить запись</button></form><div id="journal-history" class="card">Загружаем записи…</div><div class="disclaimer">Вся информация носит развлекательный характер и не является профессиональной консультацией.</div>`;
  if (!telegram?.initData) { $('#journal-history').textContent = 'Дневник доступен после открытия приложения в Telegram.'; $('#journal-form').hidden = true; return; }
  $('#journal-form').addEventListener('submit', async event => {
    event.preventDefault();
    const payload = Object.fromEntries(new FormData(event.currentTarget).entries());
    const response = await apiFetch('/api/journal', {method:'POST', body:JSON.stringify(payload)});
    if (!response.ok) { alert((await response.json()).error || 'Не удалось сохранить запись'); return; }
    renderJournal();
  });
  const response = await apiFetch('/api/journal');
  const data = await response.json();
  $('#journal-history').innerHTML = `<h3>История</h3>${(data.entries || []).slice().reverse().map(entry => `<article class="journal-entry"><strong>${escapeHtml(entry.date)} · ${escapeHtml(entry.moon)}</strong><p>${escapeHtml(entry.mood)}</p><p>${escapeHtml(entry.dream)}</p><p>${escapeHtml(entry.reflection)}</p></article>`).join('') || '<p>Записей пока нет.</p>'}`;
}

function renderDaily() {
  const target = $("#view-daily");
  if (!state.chart) {
    target.innerHTML = `<div class="empty card"><h2>Ваш прогноз ещё не готов</h2><p>Постройте натальную карту — и получите персональную подсказку от космоса.</p><button class="primary-button" onclick="showView('home')">Указать данные рождения →</button></div>`;
    return;
  }
  target.innerHTML = `<div class="result-header"><p class="eyebrow">ЕЖЕДНЕВНЫЙ МОДУЛЬ</p><h2>Ваш ориентир на сегодня</h2><p>Персональный прогноз на основе карты, чисел и Арканов</p></div><div id="daily-reading" class="card ai-card"><div class="section-heading"><span class="step">СИГНАЛЫ КОСМОСА</span><h2>Настраиваем прогноз…</h2></div></div><div id="forecast-history" class="card"><h3>История прогнозов</h3><p>Загружаем…</p></div><div class="card daily-return-card"><h3>Возвращайтесь каждый день</h3><p>Новые формулировки и подсказки помогают замечать возможности, а не жить на автопилоте.</p><button class="primary-button" onclick="showView('profile')">Открыть ежедневный доступ →</button></div><div class="disclaimer">${escapeHtml(state.chart.disclaimer)}</div>`;
  loadDailyForecast();
  loadForecastHistory();
}

async function loadForecastHistory() {
  const target = $('#forecast-history');
  if (!target) return;
  if (!telegram?.initData) { target.innerHTML = '<h3>История прогнозов</h3><p>Откройте приложение в Telegram.</p>'; return; }
  try {
    const response = await apiFetch('/api/forecast-history');
    const data = await response.json();
    target.innerHTML = `<h3>История прогнозов</h3>${(data.history || []).slice().reverse().map(item => `<article class="journal-entry"><strong>${escapeHtml(item.date)} · ${escapeHtml(item.period)}</strong><p>${escapeHtml(item.text)}</p><button type="button" data-id="${escapeHtml(item.id)}" data-useful="true" ${item.useful === true ? 'disabled' : ''}>Полезно</button><button type="button" data-id="${escapeHtml(item.id)}" data-useful="false" ${item.useful === false ? 'disabled' : ''}>Не подошло</button></article>`).join('') || '<p>Прогнозов пока нет.</p>'}`;
    target.querySelectorAll('[data-useful]').forEach(button => button.addEventListener('click', async () => {
      await apiFetch('/api/forecast-feedback', {method:'POST', body:JSON.stringify({id:button.dataset.id, useful:button.dataset.useful === 'true'})});
      loadForecastHistory();
    }));
  } catch { target.textContent = 'Историю пока не удалось загрузить.'; }
}

async function loadDailyForecast() {
  const target = $("#daily-reading"); if (!target) return;
  try {
    const response = await apiFetch("/api/forecast/day", {
      method: "POST",
      body: JSON.stringify({ userId: state.userId, firstName: state.chart.firstName || "", chart: state.chart })
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Не удалось загрузить прогноз");
    target.innerHTML = `<div class="section-heading"><span class="step">СИГНАЛЫ КОСМОСА</span><h2>Ваш прогноз на сегодня</h2></div><div class="ai-text">${escapeHtml(data.text)}</div><p class="muted">Прогноз обновляется каждый день.</p>`;
    $("#daily-text").textContent = data.text.split("\n").find((line) => line.trim()) || "Ваша персональная подсказка готова.";
  } catch (error) {
    target.innerHTML = `<div class="section-heading"><span class="step">ПРОГНОЗ</span><h2>Не удалось загрузить</h2></div><p>${escapeHtml(error.message)}</p>`;
  }
}

function renderNatalWheel(chart) {
  const signs = ["♈︎","♉︎","♊︎","♋︎","♌︎","♍︎","♎︎","♏︎","♐︎","♑︎","♒︎","♓︎"];
  const point = (angle, radius) => { const radians = (angle - 90) * Math.PI / 180; return [180 + Math.cos(radians) * radius, 180 + Math.sin(radians) * radius]; };
  const spokes = signs.map((_, index) => { const [x,y] = point(index*30, 147); const [x2,y2] = point(index*30, 104); return `<line x1="${x}" y1="${y}" x2="${x2}" y2="${y2}"/>`; }).join("");
  const labels = signs.map((sign, index) => { const [x,y] = point(index*30+15, 127); return `<text x="${x}" y="${y+7}" text-anchor="middle">${sign}</text>`; }).join("");
  const planets = chart.planets.map((planet, index) => { const [x,y] = point(planet.longitude, 83 - (index%3)*7); return `<g class="natal-planet"><circle cx="${x}" cy="${y}" r="7"/><text x="${x}" y="${y-12}" text-anchor="middle">${escapeHtml(planet.name.slice(0,2))}</text></g>`; }).join("");
  const byName = Object.fromEntries(chart.planets.map((planet) => [planet.name, planet]));
  const aspects = chart.aspects.map((aspect) => { const a=byName[aspect.first], b=byName[aspect.second]; if (!a || !b) return ""; const [x1,y1]=point(a.longitude,78), [x2,y2]=point(b.longitude,78); return `<line class="natal-aspect" x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}"/>`; }).join("");
  return `<svg class="natal-wheel" viewBox="0 0 360 360" role="img" aria-label="Натальная карта: знаки, планеты и рассчитанные аспекты"><circle class="natal-ring" cx="180" cy="180" r="158"/><circle class="natal-ring" cx="180" cy="180" r="104"/><circle class="natal-inner" cx="180" cy="180" r="55"/><g class="natal-spokes">${spokes}</g><g class="natal-signs">${labels}</g><g>${aspects}</g>${planets}<text class="natal-center" x="180" y="186" text-anchor="middle">✦</text></svg>`;
}

function renderChart() {
  const target = $("#view-chart");
  if (!state.chart) { target.innerHTML = `<div class="empty card"><h2>Карта ещё не построена</h2><p>Заполните данные рождения на главной.</p><button class="primary-button" onclick="showView('home')">К форме рождения</button></div>`; return; }
  const planets = state.chart.planets.map((planet) => `<details class="planet-details"><summary class="planet-row"><span>${planet.name}${planet.retrograde ? " ℞" : ""}</span><strong>${planet.sign}</strong><em>${planet.degree.toFixed(1)}°${planet.house ? ` · дом ${planet.house}` : ''}</em></summary><p><b>Что означает:</b> ${escapeHtml(planet.meaning)}</p>${planet.houseMeaning ? `<p><b>Тема дома:</b> ${escapeHtml(planet.houseMeaning)}</p>` : ''}</details>`).join("");
  const aspectMeanings = {соединение:'Темы усиливают друг друга.', секстиль:'Темы могут поддерживать друг друга при осознанном действии.', тригон:'Темам легче взаимодействовать.', квадрат:'Между темами может ощущаться напряжение.', оппозиция:'Полезно искать баланс между двумя полюсами.'};
  const aspects = state.chart.aspects.map((aspect) => `<details class="planet-details"><summary class="aspect-row"><span>${escapeHtml(aspect.first)} — ${escapeHtml(aspect.second)}</span><strong>${escapeHtml(aspect.type)}</strong><em>${escapeHtml(aspect.orb)}°</em></summary><p>${escapeHtml(aspectMeanings[aspect.type] || 'Связь двух тем карты.')}</p></details>`).join("");
  const sections = (state.chart.interpretationSections || []).map((section) => `<article class="interpretation-section"><h3>${escapeHtml(section.title)}</h3><p>${escapeHtml(section.text)}</p></article>`).join("");
  const actions = (state.chart.practicalActions || []).map((action) => `<li>${escapeHtml(action)}</li>`).join("");
  const detailedAspects = (state.chart.interpretationAspects || []).map((aspect) => `<article class="interpretation-section"><h3>${escapeHtml(aspect.title)}</h3><p>${escapeHtml(aspect.text)}</p></article>`).join("");
  target.innerHTML = `<div class="result-header"><p class="eyebrow">ВАША КАРТА ГОТОВА</p><h2>${escapeHtml(state.chart.zodiac)} <span>·</span> ${escapeHtml(state.chart.place)}</h2><p>${escapeHtml(state.chart.birthDate)} · ${escapeHtml(state.chart.birthTime)}${state.chart.houses ? ` · система домов ${escapeHtml(state.chart.houses.system)}` : ' · без домов и Асцендента'}</p></div><div class="chart-wheel"><div class="wheel-orbit"><div class="wheel-core">✦<small>${state.chart.zodiac}</small></div></div></div><div class="card guide-card"><div class="section-heading"><span class="step">КАК ЧИТАТЬ</span><h2>Карта простыми словами</h2></div><p><b>Планета</b> — какая жизненная сила проявляется. <b>Знак</b> — каким способом она проявляется. <b>Дом</b> — в какой сфере жизни это заметнее всего. Нажмите на любую планету, чтобы открыть расшифровку.</p></div><div class="card detailed-report"><div class="section-heading"><span class="step">01</span><h2>Ваш персональный разбор</h2></div><p class="report-lead">${state.chart.timeKnown ? 'Каждый вывод опирается на планету, знак и дом.' : 'Без времени рождения показаны только доступные расчёты.'}</p>${sections}<div class="actions-box"><h3>Что попробовать на практике</h3><ol>${actions}</ol></div></div><div class="card"><div class="section-heading"><span class="step">02</span><h2>Планеты и знаки</h2></div>${planets}</div>${state.chart.timeKnown ? `<div class="card"><div class="section-heading"><span class="step">03</span><h2>Аспекты</h2></div>${aspects}${detailedAspects}<p class="explain-text">Аспект показывает, как две жизненные темы взаимодействуют.</p></div>` : ''}${lockedBlock()}<div class="disclaimer">${state.chart.disclaimer}</div>`;
  target.querySelector('.chart-wheel').innerHTML = renderNatalWheel(state.chart);
  target.querySelector('.result-header h2').textContent = 'Натальная карта';
  target.querySelector('.result-header p:last-child').textContent = `${state.chart.zodiac} · ${state.chart.place} · ${state.chart.birthDate}`;
  addSectionBack(target);
  target.querySelector('.detailed-report').classList.add('hidden');
  target.querySelector('.chart-wheel').insertAdjacentHTML('beforebegin', `<div class="chart-tabs"><button type="button" class="active" data-chart-tab="map">Карта</button><button type="button" data-chart-tab="reading">Разбор</button><button type="button" data-chart-tab="planets">Планеты</button><button type="button" data-chart-tab="houses" ${state.chart.houses ? '' : 'disabled'}>Дома</button></div>`);
  const sun = state.chart.planets.find(planet => planet.name === 'Солнце');
  const moon = state.chart.planets.find(planet => planet.name === 'Луна');
  const zodiacSigns = ['Овен','Телец','Близнецы','Рак','Лев','Дева','Весы','Скорпион','Стрелец','Козерог','Водолей','Рыбы'];
  const ascendant = state.chart.houses?.ascendant;
  target.querySelector('.chart-wheel').insertAdjacentHTML('afterend', `<div class="chart-summary"><button type="button" class="chart-feature" data-summary-tab="planets"><span>☼</span><strong>Солнце в ${escapeHtml(signIn(sun?.sign || state.chart.zodiac))}</strong><small>${escapeHtml(sun?.meaning || 'Основная тема карты')}</small><em>›</em></button><div class="chart-facts">${moon ? `<button type="button" data-summary-tab="planets"><span>☾</span>Луна в ${escapeHtml(signIn(moon.sign))} <em>›</em></button>` : ''}${ascendant != null ? `<button type="button" data-summary-tab="houses"><span>↗</span>Асцендент в ${signIn(zodiacSigns[Math.floor(Number(ascendant) / 30)] || '—')} <em>›</em></button>` : ''}<button type="button" data-summary-tab="reading"><span>⚖</span>Расшифровка карты <em>›</em></button></div></div><div class="card chart-houses hidden"><h2>Планеты в домах</h2>${state.chart.houses ? state.chart.planets.filter(planet => planet.house).map(planet => `<p class="chart-house-row"><span>${escapeHtml(planet.name)}</span><strong>${planet.house}-й дом</strong></p>`).join('') : '<p>Для домов нужно точное время рождения.</p>'}</div>`);
  target.querySelectorAll('[data-summary-tab]').forEach(button => button.addEventListener('click', () => target.querySelector(`[data-chart-tab="${button.dataset.summaryTab}"]`)?.click()));
  target.querySelectorAll('[data-chart-tab]').forEach((button) => button.addEventListener('click', () => {
    target.querySelectorAll('[data-chart-tab]').forEach(item => item.classList.toggle('active', item === button));
    const tab = button.dataset.chartTab;
    target.querySelector('.chart-wheel').classList.toggle('hidden', tab !== 'map');
    target.querySelector('.chart-summary').classList.toggle('hidden', tab !== 'map');
    target.querySelector('.guide-card').classList.toggle('hidden', tab !== 'map');
    target.querySelector('.detailed-report').classList.toggle('hidden', tab !== 'reading');
    target.querySelector('.chart-houses').classList.toggle('hidden', tab !== 'houses');
    target.querySelectorAll('.planet-details').forEach(item => item.closest('.card')?.classList.toggle('hidden', tab === 'reading' || tab === 'houses' || tab === 'map'));
  }));
  target.querySelectorAll('.planet-details').forEach(item => item.closest('.card')?.classList.add('hidden'));
  target.insertAdjacentHTML('beforeend', `<div class="card"><div class="section-heading"><span class="step">ВОПРОС</span><h2>Спросить свою карту</h2></div><textarea id="chart-question" maxlength="500" rows="3" placeholder="Что помогает мне находить опору?"></textarea><button class="primary-button" id="ask-chart">Получить ответ</button><div id="chart-answer"></div></div><button class="secondary-button" id="share-card">Создать карточку для публикации ↗</button>`);
  $('#ask-chart').addEventListener('click', askChart);
  $('#share-card').addEventListener('click', shareImageCard);
}

async function askChart() {
  const field = $('#chart-question');
  const target = $('#chart-answer');
  if (!telegram?.initData) { target.textContent = 'Откройте приложение в Telegram.'; return; }
  target.textContent = 'Готовим ответ…';
  const response = await apiFetch('/api/ask-chart', {method:'POST', body:JSON.stringify({question:field.value})});
  const data = await response.json();
  target.textContent = response.ok ? data.answer : (data.error || 'Ответ временно недоступен');
}

async function shareImageCard() {
  if (!state.chart) return;
  const canvas = document.createElement('canvas'); canvas.width = 1080; canvas.height = 1350;
  const ctx = canvas.getContext('2d');
  const gradient = ctx.createLinearGradient(0, 0, 1080, 1350); gradient.addColorStop(0, '#08251d'); gradient.addColorStop(1, '#1b5440');
  ctx.fillStyle = gradient; ctx.fillRect(0, 0, 1080, 1350);
  ctx.strokeStyle = '#d4af37'; ctx.lineWidth = 3; ctx.strokeRect(70, 70, 940, 1210);
  ctx.textAlign = 'center'; ctx.fillStyle = '#e5c777'; ctx.font = '44px Georgia'; ctx.fillText('☾  ASTROLOG NM  ✦', 540, 240);
  ctx.fillStyle = '#f8f5ff'; ctx.font = '76px Georgia'; ctx.fillText(state.chart.zodiac, 540, 610);
  ctx.font = '38px Georgia'; ctx.fillText(`Число пути ${state.chart.lifePath}`, 540, 700);
  ctx.fillStyle = '#aaa4c5'; ctx.font = '25px sans-serif'; ctx.fillText('Карта для размышления · без личных данных', 540, 1120);
  const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
  if (!blob) return;
  const file = new File([blob], 'astro-card.png', {type:'image/png'});
  if (navigator.canShare?.({files:[file]})) await navigator.share({files:[file], title:'Моя карта Astro App'});
  else { const link = document.createElement('a'); link.href = URL.createObjectURL(blob); link.download = file.name; link.click(); setTimeout(() => URL.revokeObjectURL(link.href), 1000); }
}

function renderNumbers() {
  const chart = state.chart;
  const meanings = Object.entries(chart?.numberMeanings || {}).map(([key, item]) => `<details class="meaning-row"><summary><b>${item.title}</b><span>+</span></summary><p>${item.text}</p></details>`).join("");
  $("#view-numbers").innerHTML = chart ? `<div class="result-header"><p class="eyebrow">НУМЕРОЛОГИЯ</p><h2>Ваши ключи</h2><p>Дата ${chart.birthDate}${chart.nameNumber ? ` · ${escapeHtml(chart.place)}` : ""}</p></div><div id="ai-numerology" class="card ai-card"><div class="section-heading"><span class="step">СИГНАЛЫ КОСМОСА</span><h2>Готовим нумерологический разбор…</h2></div></div><div class="stats-grid"><article class="stat-card accent"><small>ЧИСЛО ЖИЗНЕННОГО ПУТИ</small><strong>${chart.lifePath}</strong><p>Главный вектор опыта</p></article><article class="stat-card"><small>ЧИСЛО ДУШИ</small><strong>${chart.soulNumber}</strong><p>Внутренняя мотивация</p></article></div>${chart.nameNumber ? `<div class="card"><div class="section-heading"><span class="step">ИМЯ</span><h2>Число имени</h2></div><div class="big-number">${chart.nameNumber}</div><p>Звучание имени раскрывает способ проявления себя.</p></div>` : ""}<div class="card"><div class="section-heading"><span class="step">МАТРИЦА</span><h2>Квадрат Пифагора</h2></div><p class="explain-text">Количество цифр показывает, насколько заметно качество числа в дате. Ноль означает, что качество раскрывается через осознанную практику, а не автоматически.</p><div class="matrix">${Object.entries(chart.matrix).map(([key, value]) => `<div class="matrix-cell"><small>${key}</small><strong>${value || "—"}</strong></div>`).join("")}</div></div><div class="card"><div class="section-heading"><span class="step">СПРАВКА</span><h2>Что означает каждая цифра</h2></div>${meanings}</div><div class="disclaimer">${chart.disclaimer}</div>` : `<div class="empty card"><h2>Откройте свои числа</h2><p>Сначала постройте натальную карту.</p></div>`;
  if (chart) loadAiInterpretation("numerology", "#ai-numerology");
}

let destinyRequest = 0;
function renderDestiny() {
  const target = $("#view-destiny");
  const birthDate = state.chart?.birthDate || "";
  target.innerHTML = `<div class="result-header"><p class="eyebrow">22 СТАРШИХ АРКАНА</p><h2>Матрица судьбы</h2><p>Символическая карта по дате рождения</p></div><div class="card"><form id="destiny-form"><label>Дата рождения<input id="destiny-date" type="date" value="${escapeHtml(birthDate)}" required></label><button class="primary-button" type="submit">Построить матрицу <span>◇</span></button></form><p class="hint">Время и место рождения не нужны.</p></div><div id="destiny-result"></div>`;
  addSectionBack(target);
  target.querySelector('.result-header p:last-child').textContent = 'Анализ по 22 энергиям (Арканам)';
  if (birthDate) {
    target.querySelector('.card').classList.add('hidden');
    target.querySelector('.result-header').insertAdjacentHTML('beforeend', `<button type="button" class="destiny-change-date">Дата ${escapeHtml(birthDate)} · изменить</button>`);
    target.querySelector('.destiny-change-date').addEventListener('click', () => target.querySelector('.card').classList.toggle('hidden'));
  }
  $("#destiny-form").addEventListener("submit", (event) => { event.preventDefault(); loadDestiny($("#destiny-date").value); });
  if (birthDate) loadDestiny(birthDate);
}

async function loadDestiny(birthDate) {
  const requestId = ++destinyRequest;
  const target = $("#destiny-result");
  target.innerHTML = `<div class="card">Рассчитываем матрицу…</div>`;
  try {
    const response = await fetch(`/api/destiny-matrix?birthDate=${encodeURIComponent(birthDate)}`);
    const data = await response.json();
    if (requestId !== destinyRequest) return;
    if (!response.ok) throw new Error(data.error || "Не удалось построить матрицу.");
    drawDestiny(data);
  } catch (error) { if (requestId === destinyRequest) target.innerHTML = `<div class="card" role="alert">${escapeHtml(error.message)}</div>`; }
}

function drawDestiny(data) {
  const positions = data.positions;
  const labels = {A:"День", B:"Месяц", C:"Год", D:"Итог", E:"Центр", F:"Род отца · верх", G:"Род матери · верх", H:"Род отца · низ", I:"Род матери · низ", D1:"Хвост · начало", D2:"Хвост · середина", C1:"Денежный выход", heart:"Сердце", balance:"Баланс", money:"Деньги", sky:"Небо", earth:"Земля", personalPurpose:"Личное", maleLine:"Мужская линия", femaleLine:"Женская линия", socialPurpose:"Социальное", spiritualPurpose:"Духовное", planetaryPurpose:"Планетарное"};
  const coords = {A:[38,200], B:[200,38], C:[362,200], D:[200,362], E:[200,200], F:[85,85], G:[315,85], H:[315,315], I:[85,315]};
  for (const key of ["A","B","C","D","F","G","H","I"]) {
    const [x,y] = coords[key];
    coords[`${key}1`] = [Math.round(200 + (x-200)*0.38), Math.round(200 + (y-200)*0.38)];
    coords[`${key}2`] = [Math.round(200 + (x-200)*0.7), Math.round(200 + (y-200)*0.7)];
  }
  const line = (points, kind="") => `<polyline points="${points.map((key) => coords[key].join(",")).join(" ")}" class="destiny-line ${kind}"/>`;
  const nodes = Object.entries(coords).map(([key,[x,y]]) => `<g class="destiny-node ${key === "E" ? "center" : key.length === 1 ? "primary" : ""}" data-key="${key}" role="button" tabindex="0" aria-label="${escapeHtml(labels[key] || key)}: ${positions[key].number}, ${escapeHtml(positions[key].arcana)}"><circle cx="${x}" cy="${y}" r="${key === "E" ? 28 : key.length === 1 ? 20 : 11}"/><text x="${x}" y="${y+5}" text-anchor="middle">${positions[key].number}</text></g>`).join("");
  const svg = `<svg class="destiny-map" viewBox="0 0 400 400" aria-label="Схема матрицы судьбы">${line(["A","B","C","D","A"])}${line(["F","G","H","I","F"])}${line(["A","E","C"])}${line(["B","E","D"])}${line(["F","E","H"],"ancestry")}${line(["G","E","I"],"ancestry")}${nodes}</svg>`;
  const card = (key) => { const p=positions[key]; return `<button type="button" class="destiny-position" data-key="${key}"><small>${escapeHtml(labels[key] || key)}</small><strong>${p.number} · ${escapeHtml(p.arcana)}</strong><span>${escapeHtml(p.theme)}</span></button>`; };
  const group = (title, keys, description, panel) => `<section class="card destiny-group hidden" data-destiny-panel="${panel}"><div class="section-heading"><h2>${title}</h2></div><p class="explain-text">${description}</p><div class="destiny-list">${keys.map(card).join("")}</div></section>`;
  $("#destiny-result").innerHTML = `<div class="destiny-tabs"><button type="button" class="active" data-destiny-tab="scheme">Схема</button><button type="button" data-destiny-tab="reading">Разбор</button><button type="button" data-destiny-tab="resources">Ресурсы</button><button type="button" data-destiny-tab="ancestry">Род</button></div><div class="card destiny-diagram" data-destiny-panel="scheme">${svg}<p class="hint">Нажмите на число, чтобы увидеть расчёт.</p><div id="destiny-detail" class="destiny-detail hidden" aria-live="polite"></div></div><button type="button" class="destiny-feature" data-destiny-tab="reading"><span>${positions.E.number}</span><div><strong>Твоя главная энергия</strong><small>${escapeHtml(positions.E.arcana)} · ${escapeHtml(positions.E.theme)}</small></div><em>›</em></button><div class="destiny-links" data-destiny-panel="scheme"><button data-destiny-tab="reading">◎ &nbsp; Предназначение <em>›</em></button><button data-destiny-tab="reading">◈ &nbsp; Финансы и реализация <em>›</em></button><button data-destiny-tab="reading">♡ &nbsp; Отношения <em>›</em></button><button data-destiny-tab="ancestry">⚖ &nbsp; Родовые программы <em>›</em></button></div>${group("Основные позиции",data.main.filter((key)=>key!=="E"),"День, месяц, год, итог и диагональный квадрат.","reading")}${group("Линия отношений",data.relationships,"Последовательность D1 → сердце → баланс.","reading")}${group("Денежный канал",data.finance,"Последовательность баланс → деньги → C1. Это не финансовый прогноз.","reading")}${group("Предназначение",data.purposes,"Небо, земля и производные направления в выбранной методике.","reading")}${group("Таланты и способности",data.talents,"Верхний луч: символические сильные стороны и способы их раскрывать.","resources")}${group("Кармические задачи",data.karmicTasks,"Нижний луч D1 → D2 → D; темы для самоанализа, не приговор.","resources")}${group("Родовые программы",["F","H","maleLine","G","I","femaleLine"],"Мужская диагональ F–E–H и женская G–E–I. Не описывает реальную историю семьи.","ancestry")}<div class="disclaimer">${escapeHtml(data.disclaimer)}<br>Метод: расширенная октаграмма, свёртка суммой цифр. 8 — Справедливость, 11 — Сила.</div>`;
  const select = (key) => { const p=positions[key]; $("#destiny-detail").classList.remove("hidden"); $("#destiny-detail").innerHTML = `<b>${escapeHtml(labels[key] || key)} · ${p.number} ${escapeHtml(p.arcana)}</b><p>${escapeHtml(p.theme)}. Формула: ${escapeHtml(p.formula)}.</p>`; };
  $("#destiny-result").onclick = (event) => { const element=event.target.closest("[data-key]"); if (element) select(element.dataset.key); const tab=event.target.closest('[data-destiny-tab]'); if (tab) { const choice=tab.dataset.destinyTab; $("#destiny-result").querySelectorAll('[data-destiny-panel]').forEach(panel => panel.classList.toggle('hidden', panel.dataset.destinyPanel !== choice)); $("#destiny-result").querySelectorAll('.destiny-tabs button').forEach(button => button.classList.toggle('active', button.dataset.destinyTab === choice)); } };
  $("#destiny-result").onkeydown = (event) => { if ((event.key === "Enter" || event.key === " ") && event.target.matches(".destiny-node")) { event.preventDefault(); select(event.target.dataset.key); } };
}

function tarotCardArt(card, className = "") {
  const id = card?.id || (Number.isInteger(Number(card?.number)) ? `major-${Number(card.number)}` : "");
  if (!/^major-(?:[1-9]|1\d|2[0-2])$|^minor-(?:Жезлы|Кубки|Мечи|Пентакли)-(?:[1-9]|10|Паж|Рыцарь|Королева|Король)$/.test(id)) return "";
  return `<img class="tarot-art ${className}" src="/tarot/${encodeURIComponent(id)}.jpg" alt="${escapeHtml(card.name)}" loading="lazy" decoding="async">`;
}

function renderTarot() {
  const target = $("#view-tarot");
  target.innerHTML = `<div class="result-header"><p class="eyebrow">ТАРО · ОСОЗНАННЫЙ РАСКЛАД</p><h2>Задайте вопрос картам</h2><p>Карты помогают увидеть взаимосвязи, но не выносят приговоров.</p></div><div id="tarot-arcana-container">${renderTarotArcana()}</div><div class="card tarot-form"><div class="section-heading"><span class="step">01</span><h2>Схема и тема</h2></div><label>Тип расклада<select id="tarot-spread"></select></label><div id="tarot-topics" class="tarot-topics"><span class="muted">Загрузка тем…</span></div><label>Ваш вопрос<textarea id="tarot-question" rows="4" placeholder="Сформулируйте вопрос конкретно и про себя"></textarea></label><button class="primary-button" id="tarot-draw">Перемешать и вытянуть карты <span>✦</span></button><p class="hint">Бесплатно доступен 1 расклад в день. Подписка снимает дневной лимит.</p></div><div id="tarot-day" class="card"></div><div id="tarot-result"></div><div class="disclaimer">Карты Таро — инструмент для размышления, а не окончательный приговор. Всё в ваших руках.</div>`;
  if (state.chart?.birthDate) fetch(`/api/tarot/arcana?birthDate=${encodeURIComponent(state.chart.birthDate)}`).then((response) => response.json()).then((data) => { state.chart.personalArcana = data.personalArcana; $("#tarot-arcana-container").innerHTML = renderTarotArcana(data.personalArcana); });
  fetch("/api/tarot/topics").then((response) => response.json()).then((data) => {
    $("#tarot-spread").innerHTML = Object.entries(data.spreads).map(([id, spread]) => `<option value="${id}">${escapeHtml(spread.title)} · ${escapeHtml(spread.description)}</option>`).join("");
    $("#tarot-topics").innerHTML = data.topics.map((topic, index) => `<button class="tarot-topic ${index === 0 ? "selected" : ""}" data-topic="${topic.id}" data-question="${escapeHtml(topic.question)}">${escapeHtml(topic.title)}</button>`).join("");
    document.querySelectorAll(".tarot-topic").forEach((button) => button.addEventListener("click", () => {
      document.querySelectorAll(".tarot-topic").forEach((item) => item.classList.remove("selected")); button.classList.add("selected");
      $("#tarot-question").value = button.dataset.question;
    }));
    $("#tarot-question").value = data.topics[0].question;
    fetch(`/api/tarot/card-of-day?userId=${encodeURIComponent(state.userId)}`).then((response) => response.json()).then((day) => { $("#tarot-day").innerHTML = `<div class="section-heading"><span class="step">✦</span><h2>Карта дня · ${escapeHtml(day.card.name)}</h2></div><div class="tarot-day-content">${tarotCardArt(day.card, "tarot-day-art")}<div><p>${escapeHtml(day.card.fullUpright)}</p><p class="muted">${escapeHtml(day.message)}</p></div></div>`; });
    loadTarotHistory();
  });
  $("#tarot-draw").addEventListener("click", drawTarot);
}

async function drawTarot() {
  const button = $("#tarot-draw"); const topic = document.querySelector(".tarot-topic.selected");
  button.disabled = true; button.innerHTML = "Колода перемешивается <span>✦</span>";
  const response = await apiFetch("/api/tarot/spread", {method: "POST", body: JSON.stringify({userId: state.userId, topicId: topic?.dataset.topic, spreadType: $("#tarot-spread").value, question: $("#tarot-question").value, birthDate: state.chart?.birthDate})});
  const data = await response.json();
  button.disabled = false; button.innerHTML = "Перемешать и вытянуть 3 карты <span>✦</span>";
  if (!response.ok) {
    const isLimit = data.error === "daily_tarot_limit";
    $("#tarot-result").innerHTML = `<div class="card locked"><h2>${isLimit ? "Расклад на сегодня уже использован" : "Расклад недоступен"}</h2><p>${escapeHtml(data.message || "Не удалось выполнить расклад.")}</p>${isLimit ? '<button class="primary-button" onclick="showView(\'profile\')">Открыть подписку</button>' : ""}</div>`;
    return;
  }
  const arcanaAfterSpread = data.personalArcana ? `<div class="card tarot-arcana-after"><div class="section-heading"><span class="step">04</span><h2>Ваши персональные Арканы в этом раскладе</h2></div><p class="tarot-arcana-intro">Это не предсказание, а личный контекст: он помогает понять, почему тема расклада может быть для вас значимой.</p>${Object.entries({personality:"Личность",destiny:"Судьба",additional:"Социальная реализация"}).map(([key, title]) => `<article class="tarot-after-item"><strong>${title}: ${data.personalArcana[key].number} · ${escapeHtml(data.personalArcana[key].name)}</strong><p>${escapeHtml(data.personalArcana[key].description)}</p><p class="tarot-arcana-meaning"><b>Краткое значение карты:</b> ${escapeHtml(data.personalArcana[key].drawnMeaning)}</p></article>`).join("")}</div>` : "";
  $("#tarot-result").innerHTML = `<div class="tarot-spread"><div class="section-heading"><span class="step">02</span><h2>${escapeHtml(data.spread.title)} · ${escapeHtml(data.topic.title)}</h2></div><p class="tarot-question">«${escapeHtml(data.question)}»</p><div class="tarot-cards">${data.cards.map((card) => `<article class="tarot-card"><div class="tarot-card-inner"><div class="tarot-back">✦<small>ASTRO TAROT</small></div><div class="tarot-front">${tarotCardArt(card, card.reversed ? "tarot-art-reversed" : "")}</div></div><h3>${escapeHtml(card.name)}${card.reversed ? " · перевёрнутая" : ""}</h3><p class="muted">${escapeHtml(card.position)}</p><p class="muted">${escapeHtml(card.positionPrompt)}</p></article>`).join("")}</div><div class="card tarot-summary"><div class="section-heading"><span class="step">03</span><h2>Послание карт</h2></div><div class="ai-text">${escapeHtml(data.aiInterpretation)}</div><p class="muted">${data.disclaimer}</p></div>${arcanaAfterSpread}<button class="secondary-button" onclick="shareTarot()">Поделиться раскладом ↗</button></div>`;
}

async function loadAiInterpretation(kind, selector = "#ai-chart") {
  const target = $(selector); if (!target) return;
  try {
    const response = await apiFetch("/api/interpretation", {method:"POST", body:JSON.stringify({chart:state.chart, kind})});
    const data = await response.json();
    target.innerHTML = `<div class="section-heading"><span class="step">ПОСЛАНИЕ КОСМОСА</span><h2>Персональный разбор</h2></div><div class="ai-text">${escapeHtml(data.text || "Разбор временно недоступен.")}</div>`;
  } catch (error) {
    target.innerHTML = `<div class="section-heading"><span class="step">РАЗБОР</span><h2>Временно недоступен</h2></div><p class="muted">Основная карта уже готова. Попробуйте обновить раздел позже.</p>`;
  }
}

function renderTarotArcana(arcana = state.chart?.personalArcana) {
  if (!arcana) return `<div class="card tarot-arcana-empty"><div class="section-heading"><span class="step">АРКАНЫ</span><h2>Ваши персональные Арканы</h2></div><p>Постройте натальную карту, чтобы рассчитать Арканы только по дате рождения и использовать их в раскладах.</p><button class="secondary-button" onclick="showView('home')">Ввести дату рождения →</button></div>`;
  const items = [
    ["personality", "Аркан Личности", "характер и способ проявлять себя"],
    ["destiny", "Аркан Судьбы", "предназначение и общий жизненный тон"],
    ["additional", "Дополнительный Аркан", "социальная реализация"],
  ];
  return `<section class="card tarot-arcana-block"><div class="section-heading"><span class="step">АРКАНЫ</span><h2>Ваши персональные Арканы</h2></div><p class="tarot-arcana-intro">Расчёт выполнен только по дате рождения <b>${escapeHtml(state.chart.birthDate)}</b>. Аркан Судьбы задаёт общий тон интерпретации раскладов, но не определяет единственный исход.</p><div class="tarot-arcana-list">${items.map(([key, title, subtitle]) => `<article class="tarot-arcana-item">${tarotCardArt(arcana[key], "tarot-arcana-art")}<div><p class="tarot-arcana-label">${title}</p><h3>${escapeHtml(arcana[key].name)}</h3><p class="tarot-arcana-subtitle">${subtitle}</p><p>${escapeHtml(arcana[key].description)}</p><p class="tarot-arcana-meaning"><b>Если выпала:</b> ${escapeHtml(arcana[key].drawnMeaning)}</p><div class="tarot-arcana-sides"><span><b>Свет</b>${escapeHtml(arcana[key].light)}</span><span><b>Тень</b>${escapeHtml(arcana[key].shadow)}</span></div></div></article>`).join("")}</div><p class="hint">Арканы помогают задавать направление для размышления. Свобода выбора остаётся за вами.</p></section>`;
}

async function loadTarotHistory() { const response = await fetch(`/api/tarot/history?userId=${encodeURIComponent(state.userId)}`); const data = await response.json(); const target = $("#tarot-day"); if (data.history?.length) target.insertAdjacentHTML("beforeend", `<details class="tarot-history"><summary>История раскладов · ${data.history.length}</summary>${data.history.slice().reverse().map((item) => `<article class="tarot-history-item"><div class="tarot-history-art">${(item.spread.cards || []).map(card => tarotCardArt(card)).join("")}</div><div><b>${escapeHtml(item.spread.topic.title)}</b><br><span class="muted">${escapeHtml(item.spread.question)}</span></div></article>`).join("")}</details>`); }

async function shareTarot() { const text = "Мой расклад Таро в Astro App помогает посмотреть на ситуацию с другой стороны."; if (navigator.share) await navigator.share({title: "Мой расклад Таро", text}); else await navigator.clipboard.writeText(text); }

function renderProfile() {
  const arcana = state.chart?.personalArcana;
  $("#view-profile").innerHTML = `<div class="result-header"><p class="eyebrow">ПРОФИЛЬ</p><h2>Ваше пространство</h2><p>ID: ${state.userId.slice(0, 8)}…</p></div>${arcana ? `<div class="card"><div class="section-heading"><span class="step">АРКАНЫ</span><h2>Ваши ключи Таро</h2></div><div class="arcana-grid">${Object.entries({personality:"Личности",destiny:"Судьбы",additional:"Дополнительный"}).map(([key, title]) => `<article><small>${title}</small><strong>${arcana[key].number} · ${escapeHtml(arcana[key].name)}</strong><p>${escapeHtml(arcana[key].description)}</p><em>Свет: ${escapeHtml(arcana[key].light)} · Тень: ${escapeHtml(arcana[key].shadow)}</em></article>`).join("")}</div></div>` : ""}<div class="card subscription-card"><div class="section-heading"><span class="step">✦</span><h2>${state.subscription ? "Подписка активна" : "Полный доступ"}</h2></div><p>${state.subscription ? (state.subscription.permanent ? "Постоянный VIP-доступ администратора." : `Доступ до ${new Date(state.subscription.expiresAt).toLocaleDateString("ru-RU")}.`) : "Доступ к расширенным раскладам и ежедневным картам."}</p>${state.subscription ? `<span class="pill">АКТИВНА</span>` : `<button class="primary-button" id="subscribe-button">Оформить · 300 Stars</button>`}</div><div class="card"><div class="section-heading"><span class="step">♡</span><h2>Совместимость</h2></div><p class="muted">Сравните число жизненного пути двух людей.</p><div class="compatibility-form"><input id="compat-date" type="date"><button class="secondary-button" id="compat-button">Сравнить карты →</button></div><div id="compat-result"></div></div><div class="card"><div class="section-heading"><span class="step">✉</span><h2>Написать администратору</h2></div><p class="muted">Задайте вопрос — сообщение попадёт в Telegram администратора.</p><textarea id="feedback-message" rows="4" placeholder="Ваше сообщение"></textarea><button class="secondary-button" id="feedback-button">Отправить сообщение</button></div><div class="card"><div class="section-heading"><span class="step">⚙</span><h2>Приватность</h2></div><p class="muted">Данные хранятся локально в демо-режиме. В production профиль шифруется и привязывается к Telegram.</p><button class="secondary-button danger" id="delete-button">Удалить все данные</button></div><div class="disclaimer">${state.chart?.disclaimer || "Вся информация носит развлекательный характер и не является профессиональной консультацией."}</div>`;
  $("#subscribe-button")?.addEventListener("click", subscribe); $("#delete-button").addEventListener("click", deleteData); $("#compat-button").addEventListener("click", compareCompatibility); $("#feedback-button").addEventListener("click", sendFeedback);
  renderExtraProfile();
}
function renderExtraProfile() {
  const box = document.createElement('div');
  box.className = 'card';
  box.innerHTML = '<h2>Настройки уведомлений</h2><label>Темы (можно выбрать несколько)<select id="notification-topic" multiple size="4"><option value="общий">Общий</option><option value="отношения">Отношения</option><option value="работа">Работа</option><option value="самочувствие">Самочувствие</option></select></label><label>Час<input id="notification-hour" type="number" min="0" max="23" value="9"></label><label>Часовой пояс<input id="notification-timezone" value="Europe/Moscow"></label><label>Частота<select id="notification-frequency"><option value="off">Выключены</option><option value="daily">Ежедневно</option><option value="weekly">Раз в неделю</option></select></label><button class="secondary-button" id="save-preferences">Сохранить</button>';
  const inviteBox = document.createElement('section');
  inviteBox.className = 'card';
  inviteBox.innerHTML = '<h2>Совместимость по приглашению</h2><p>Приглашение сначала открывается в боте. Второй человек сам решает, согласиться или отказаться.</p><button class="secondary-button" id="create-invite">Создать приглашение</button><div id="invite-result"></div><div id="invite-list"></div>';
  $('#compat-button').closest('.card').insertAdjacentElement('afterend', inviteBox);
  $('#view-profile').append(box);
  $('#save-preferences').addEventListener('click', savePreferences);
  $('#create-invite').addEventListener('click', createInvite);
  loadPreferences(); loadInvitations();
  if (invitationRefreshTimer) clearInterval(invitationRefreshTimer);
  invitationRefreshTimer = telegram?.initData ? setInterval(() => { if (!$('#view-profile').classList.contains('hidden')) loadInvitations(); }, 15000) : null;
}
let invitationRefreshTimer = null;
async function loadPreferences() {
  if (!telegram?.initData) return;
  const response = await apiFetch('/api/preferences'); if (!response.ok) return;
  const prefs = await response.json();
  [...$('#notification-topic').options].forEach(option => { option.selected = prefs.topics.includes(option.value); }); $('#notification-hour').value = prefs.hour;
  $('#notification-timezone').value = prefs.timezone; $('#notification-frequency').value = prefs.frequency;
}
async function savePreferences() {
  if (!telegram?.initData) return alert('Откройте приложение в Telegram.');
  const payload = {topics:[...$('#notification-topic').selectedOptions].map(option => option.value), hour:Number($('#notification-hour').value), timezone:$('#notification-timezone').value, frequency:$('#notification-frequency').value};
  const response = await apiFetch('/api/preferences', {method:'POST', body:JSON.stringify(payload)});
  alert(response.ok ? 'Настройки сохранены' : (await response.json()).error || 'Не удалось сохранить');
}
async function createInvite() {
  if (!telegram?.initData) return alert('Откройте приложение в Telegram.');
  const createButton = $('#create-invite'); createButton.disabled = true;
  let response, data;
  try { response = await apiFetch('/api/invitations', {method:'POST', body:'{}'}); data = await response.json(); }
  catch { $('#invite-result').textContent = 'Не удалось создать приглашение. Проверьте соединение.'; createButton.disabled = false; return; }
  createButton.disabled = false;
  if (!response.ok) { $('#invite-result').textContent = data.error || 'Не удалось создать приглашение.'; return; }
  const link = 'https://t.me/astrologNm_bot?start=compat_' + data.token;
  const shareUrl = 'https://t.me/share/url?url=' + encodeURIComponent(link) + '&text=' + encodeURIComponent('Приглашаю сравнить совместимость. Открой ссылку и выбери, согласиться или отказаться.');
  $('#invite-result').innerHTML = '<p>Отправьте приглашение через Telegram:</p><a class="invite-direct-link" href="' + escapeHtml(link) + '">Открыть ссылку на бота ↗</a><button class="secondary-button" id="share-invite" type="button">Отправить в Telegram ↗</button><button class="secondary-button" id="copy-invite" type="button">Скопировать ссылку</button><p class="muted">При отправке через Telegram выберите чат получателя — ссылка будет вставлена в сообщение.</p>';
  $('#share-invite').addEventListener('click', () => { if (telegram?.openTelegramLink) telegram.openTelegramLink(shareUrl); else location.href = shareUrl; });
  $('#copy-invite').addEventListener('click', async () => { try { await navigator.clipboard.writeText(link); $('#copy-invite').textContent = 'Ссылка скопирована'; } catch { $('#copy-invite').textContent = 'Не удалось скопировать'; } });
  loadInvitations();
}
async function loadInvitations() {
  if (!telegram?.initData) return;
  const target = $('#invite-list'); if (!target) return;
  try {
    const response = await apiFetch('/api/invitations');
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Не удалось обновить приглашения.');
    if (!$('#invite-list')) return;
    const incoming = data.invitations.filter(item => item.direction === 'incoming');
    const outgoing = data.invitations.filter(item => item.direction === 'outgoing');
    const statusText = item => item.status === 'accepted' ? `Принято · ${item.result.score}%` : item.status === 'declined' ? 'Отказ' : 'Ожидает решения';
    const row = item => `<div class="invite-status ${item.status === 'accepted' ? 'accepted' : ''}"><strong>${escapeHtml(item.otherName)} · ${escapeHtml(statusText(item))}</strong>${item.result ? `<p>${escapeHtml(item.result.summary)}</p>` : ''}${item.direction === 'incoming' && item.status === 'pending' ? `<div class="invite-actions"><button type="button" data-invite-accept="${escapeHtml(item.token)}">Согласиться</button><button type="button" data-invite-decline="${escapeHtml(item.token)}">Отказаться</button></div>` : ''}</div>`;
    target.innerHTML = `<h3>Кто пригласил вас</h3>${incoming.length ? incoming.slice(0, 10).map(row).join('') : '<p class="muted">Входящих приглашений пока нет.</p>'}<h3>Кого пригласили вы</h3>${outgoing.length ? outgoing.slice(0, 10).map(row).join('') : '<p class="muted">Исходящих приглашений пока нет.</p>'}<button class="secondary-button" type="button" id="refresh-invites">Обновить статус</button>`;
    target.querySelectorAll('[data-invite-accept]').forEach(button => button.addEventListener('click', () => { inviteToken = button.dataset.inviteAccept; showView('invite'); }));
    target.querySelectorAll('[data-invite-decline]').forEach(button => button.addEventListener('click', async () => { button.disabled = true; const response=await apiFetch('/api/invitations/decline', {method:'POST', body:JSON.stringify({token:button.dataset.inviteDecline})}); if (response.ok) loadInvitations(); else { button.disabled = false; target.insertAdjacentHTML('afterbegin', `<p role="alert">${escapeHtml((await response.json()).error || 'Не удалось отказаться.')}</p>`); } }));
    $('#refresh-invites').addEventListener('click', loadInvitations);
  } catch (error) { if ($('#invite-list')) target.textContent = error.message; }
}
async function sendFeedback() { const field = $("#feedback-message"); const message = field.value.trim(); if (!message) return alert("Введите сообщение."); const response = await apiFetch("/api/feedback", {method:"POST", body:JSON.stringify({message})}); const data = await response.json(); if (!response.ok) return alert(data.error || "Не удалось отправить сообщение."); field.value = ""; alert("Сообщение отправлено администратору."); }

function lockedBlock() { return state.subscription ? `<div class="forecast-actions"><button class="secondary-button" onclick="loadForecast('day')">Сегодня</button><button class="secondary-button" onclick="loadForecast('week')">Неделя</button><button class="secondary-button" onclick="loadForecast('month')">Месяц</button></div><div id="forecast"></div><button class="secondary-button" onclick="shareChart()">Поделиться картой ↗</button>` : `<div class="locked card"><span>✦</span><h2>Раскройте полный прогноз</h2><p>День, неделя, месяц, любовь, деньги, карьера и совместимость доступны по подписке.</p><button class="primary-button" onclick="showView('profile')">Открыть доступ</button></div>`; }
async function loadForecast(period = "day") { const response = await apiFetch(`/api/forecast/${period}?userId=${encodeURIComponent(state.userId)}`); const data = await response.json(); if (!response.ok) { $("#forecast").innerHTML = `<div class="card forecast"><p>${escapeHtml(data.error || "Прогноз временно недоступен.")}</p></div>`; return; } $("#forecast").innerHTML = `<div class="card forecast"><p class="eyebrow">ПРОГНОЗ · ${period.toUpperCase()} · УДАЧА ${data.luck}/10</p><p class="ai-text">${escapeHtml(data.text)}</p><small>${data.disclaimer}</small></div>`; }
async function shareChart() { const text = `Моя космическая карта в Astro App: ${state.chart.zodiac}, число пути ${state.chart.lifePath}.`; if (navigator.share) await navigator.share({title: "Моя карта Astro App", text}); else await navigator.clipboard.writeText(text); }
async function subscribe() {
  if (telegram?.initData) {
    const invoiceResponse = await apiFetch("/api/invoice", {method: "POST", body: JSON.stringify({userId: state.userId})});
    const invoice = await invoiceResponse.json();
    if (!invoiceResponse.ok) return alert(invoice.error || 'Не удалось создать счёт');
    telegram.openInvoice(invoice.invoiceUrl, (status) => { if (status === "paid") refreshPaidSubscription(); });
    return;
  }
  await activateSubscription();
}
async function refreshPaidSubscription() {
  for (let attempt = 0; attempt < 8; attempt++) {
    await new Promise(resolve => setTimeout(resolve, 1500));
    const response = await apiFetch('/api/access');
    if (!response.ok) continue;
    const access = await response.json();
    if (access.subscription) {
      state.subscription = access.subscription;
      localStorage.setItem('astroSubscription', JSON.stringify(state.subscription));
      renderProfile();
      return;
    }
  }
  alert('Оплата принята. Доступ обновится после подтверждения Telegram; откройте приложение снова через минуту.');
}
async function activateSubscription() { const response = await apiFetch("/api/subscribe", {method: "POST", body: JSON.stringify({userId: state.userId, plan: "monthly"})}); state.subscription = await response.json(); localStorage.setItem("astroSubscription", JSON.stringify(state.subscription)); await track("subscription_started"); renderProfile(); }
async function compareCompatibility() { const secondDate = $("#compat-date").value; if (!state.chart || !secondDate) return alert("Выберите дату рождения второго человека."); const response = await fetch("/api/compatibility", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({first: {birthDate: state.chart.birthDate}, second: {birthDate: secondDate}})}); const data = await response.json(); $("#compat-result").innerHTML = `<div class="compat-result"><strong>${data.score}%</strong><p>${data.summary}</p><small>${data.disclaimer}</small></div>`; }
async function deleteData() { if (!confirm("Удалить все данные профиля?")) return; const response = await apiFetch("/api/account", {method: "DELETE", body: JSON.stringify({userId: state.userId})}); if (!response.ok) return alert("Не удалось удалить данные. Попробуйте снова."); localStorage.clear(); location.reload(); }
async function track(name) { apiFetch("/api/analytics", {method: "POST", body: JSON.stringify({name, userId: state.userId})}).catch(() => {}); }
function apiFetch(url, options = {}) { options.headers = {...options.headers, "Content-Type": "application/json"}; if (telegram?.initData) options.headers["X-Telegram-Init-Data"] = telegram.initData; return fetch(url, options); }
if (state.chart) { $("#daily-text").textContent = "Ваша карта готова — загляните в раздел «Карта»."; }
if (inviteToken) showView('invite');
