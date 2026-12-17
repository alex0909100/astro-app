const tg = window.Telegram?.WebApp;
tg?.ready(); tg?.expand();
const $ = (id) => document.getElementById(id);
const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#039;"}[c]));
const dateText = (value) => { if (!value) return "—"; const date = new Date(value); return Number.isNaN(date.getTime()) ? String(value).slice(0, 16) : date.toLocaleString("ru-RU", {dateStyle:"short", timeStyle:"short"}); };
let state = {users:[], messages:[], actions:[], tab:"dashboard"};
async function api(url, options = {}) {
  const response = await fetch(url, {...options, headers:{"Content-Type":"application/json", "X-Telegram-Init-Data":tg?.initData || "", ...(options.headers || {})}});
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Ошибка запроса");
  return data;
}
function status(message, error=false) { $("status").textContent=message; $("status").className="notice " + (error ? "error" : "ok"); }
function tab(name) {
  state.tab=name;
  document.querySelectorAll(".tab").forEach(element => element.hidden=element.id!==`tab-${name}`);
  document.querySelectorAll("[data-tab]").forEach(button => button.classList.toggle("active", button.dataset.tab===name));
  $("page-title").textContent=({dashboard:"Обзор",users:"Пользователи",inbox:"Сообщения",activity:"Журнал действий",admins:"Администраторы"})[name];
  $("page-subtitle").textContent=({dashboard:"Пользователи и обращения",users:"Доступ и активность",inbox:"Ответы через Telegram-бота",activity:"Изменения в панели",admins:"Управление доступом"})[name];
  window.scrollTo(0,0);
}
function renderStats(stats) {
  for (const [id,key] of [["total","totalUsers"],["active","activeUsers"],["with-chart","withChart"],["vip","vipUsers"],["new-messages","newMessages"],["pending-invites","pendingInvitations"]]) $(id).textContent=stats[key] ?? 0;
  $("nav-unread").hidden=!stats.newMessages; $("nav-unread").textContent=stats.newMessages || "";
  const days=stats.registrations.slice(-14), max=Math.max(1,...days.map(item=>item.count));
  $("registrations").innerHTML=days.length ? days.map(item=>`<div class="bar" title="${esc(item.date)}: ${item.count}"><i style="height:${Math.max(7,item.count/max*100)}%"></i><span>${esc(item.date.slice(5))}</span><b>${item.count}</b></div>`).join("") : '<p class="muted">Регистраций пока нет.</p>';
}
function renderUsers() {
  const filter=$("user-filter").value, search=$("search").value.toLocaleLowerCase();
  const users=state.users.filter(user=>(filter==="all" || (filter==="vip"?user.isVip:user.isActive)) && `${user.userId} ${user.username} ${user.firstName} ${user.lastName}`.toLocaleLowerCase().includes(search));
  $("users-count").textContent=`Показано: ${users.length} из ${state.users.length}`;
  $("users").innerHTML=users.map(user=>`<tr><td><strong>${esc([user.firstName,user.lastName].filter(Boolean).join(" ") || "Без имени")}</strong><small>${esc(user.username?"@"+user.username:"ID "+user.userId)}</small></td><td>${dateText(user.registeredAt)}</td><td>${dateText(user.lastActiveAt)}<small>${esc(user.lastSource||"")}</small></td><td><span class="badge ${user.isVip?"vip":""}">${user.isVip?"VIP":"Обычный"}</span></td><td><div class="row-actions"><button data-reply-user="${esc(user.userId)}">Написать</button><button data-vip-user="${esc(user.userId)}" data-vip-value="${user.isVip?"false":"true"}">${user.isVip?"Снять VIP":"Дать VIP"}</button></div></td></tr>`).join("") || '<tr><td colspan="5" class="muted">Пользователи не найдены.</td></tr>';
}
function messageCard(item) {
  const label=({new:"Новое",answered:"Отвечено",closed:"Закрыто"})[item.status]||item.status;
  return `<article class="message"><div class="message-top"><div><strong>${esc(item.firstName||item.username||"Пользователь")}</strong><small>${esc(item.username?"@"+item.username+" · ":"")}ID ${esc(item.userId)} · ${dateText(item.createdAt)}</small></div><span class="badge ${esc(item.status)}">${esc(label)}</span></div><p>${esc(item.message)}</p>${item.reply?`<div class="reply-preview"><small>Ответ администратора</small><p>${esc(item.reply)}</p></div>`:""}<div class="row-actions"><button data-reply-id="${esc(item.id)}">Ответить</button>${item.status==="closed"?`<button data-message-status="new" data-message-id="${esc(item.id)}">Открыть</button>`:`<button data-message-status="closed" data-message-id="${esc(item.id)}">Закрыть</button>`}</div></article>`;
}
function renderMessages() {
  const filter=$("message-filter").value;
  const sorted=[...state.messages].reverse();
  const visible=sorted.filter(item=>filter==="all"||item.status===filter);
  $("feedback").innerHTML=visible.map(messageCard).join("") || '<p class="muted">Сообщений в этом разделе нет.</p>';
  $("latest-feedback").innerHTML=sorted.slice(0,3).map(messageCard).join("") || '<p class="muted">Обращений пока нет.</p>';
}
function renderAdmins(admins) {
  $("admins").innerHTML=admins.map(item=>`<div class="admin-row"><strong>${esc(item.telegramId)}</strong><small>${item.source==="environment"?"Настроен в Railway":"Добавлен в панели"}${item.protected?" · основной":""}</small>${item.source==="database"&&!item.protected?`<button data-remove-admin="${esc(item.telegramId)}">Удалить</button>`:""}</div>`).join("");
}
function renderActions() {
  const names={vip_granted:"Выдан VIP",vip_revoked:"Снят VIP",feedback_reply:"Ответ пользователю",feedback_status:"Статус обращения",admin_granted:"Добавлен администратор",admin_revoked:"Удалён администратор"};
  $("actions").innerHTML=state.actions.map(item=>`<div class="action-row"><strong>${esc(names[item.action]||item.action)}</strong><span>${esc(item.targetId||"—")}</span><small>${dateText(item.createdAt)} · ID ${esc(item.adminId)}</small></div>`).join("") || '<p class="muted">Действий пока нет.</p>';
}
async function load() {
  try {
    const [stats,users,feedback,admins,actions]=await Promise.all([api("/admin/stats"),api("/admin/users"),api("/admin/feedback"),api("/admin/admins"),api("/admin/actions")]);
    state.users=users.users; state.messages=feedback.messages; state.actions=actions.actions;
    renderStats(stats); renderUsers(); renderMessages(); renderAdmins(admins.admins); renderActions();
    status("Доступ администратора подтверждён · данные обновлены");
  } catch(error) { status(error.message,true); }
}
function openReply(userId,messageId="") {
  const user=state.users.find(item=>item.userId===userId);
  const message=state.messages.find(item=>item.id===messageId);
  $("reply-user").value=userId; $("reply-message-id").value=messageId;
  $("reply-name").textContent=user?.firstName || message?.firstName || `ID ${userId}`;
  $("reply-original").textContent=message?.message || "Сообщение будет отправлено пользователю в Telegram.";
  $("reply-dialog").showModal(); $("reply-text").focus();
}
document.addEventListener("click",async event=>{
  const button=event.target.closest("button"); if(!button) return;
  if(button.dataset.tab) { tab(button.dataset.tab); return; }
  if(button.dataset.replyId) { const item=state.messages.find(value=>value.id===button.dataset.replyId); if(item) openReply(String(item.userId),item.id); return; }
  if(button.dataset.replyUser) { openReply(button.dataset.replyUser); return; }
  if(button.dataset.messageStatus) { try { await api("/admin/feedback/status",{method:"POST",body:JSON.stringify({messageId:button.dataset.messageId,status:button.dataset.messageStatus})}); await load(); } catch(error) { status(error.message,true); } return; }
  if(button.dataset.vipUser) { const vip=button.dataset.vipValue==="true", days=vip?prompt("VIP на сколько дней?","30"):"0"; if(days===null) return; try { await api("/admin/set-vip",{method:"POST",body:JSON.stringify({userId:button.dataset.vipUser,vip,days:Number(days),notify:true})}); await load(); } catch(error) { status(error.message,true); } return; }
  if(button.dataset.removeAdmin) { if(!confirm(`Удалить администратора ${button.dataset.removeAdmin}?`)) return; try { await api("/admin/admins/remove",{method:"POST",body:JSON.stringify({telegramId:button.dataset.removeAdmin})}); await load(); } catch(error) { status(error.message,true); } }
});
$("refresh").addEventListener("click",load);
$("search").addEventListener("input",renderUsers); $("user-filter").addEventListener("change",renderUsers); $("message-filter").addEventListener("change",renderMessages);
$("close-dialog").addEventListener("click",()=>$("reply-dialog").close()); $("cancel-reply").addEventListener("click",()=>$("reply-dialog").close());
$("reply-form").addEventListener("submit",async event=>{ event.preventDefault(); const button=$("send-reply"); button.disabled=true; try { await api("/admin/feedback",{method:"POST",body:JSON.stringify({userId:$("reply-user").value,messageId:$("reply-message-id").value,message:$("reply-text").value.trim()})}); $("reply-text").value=""; $("reply-dialog").close(); await load(); } catch(error) { status(error.message,true); } finally { button.disabled=false; } });
$("admin-form").addEventListener("submit",async event=>{ event.preventDefault(); try { await api("/admin/admins",{method:"POST",body:JSON.stringify({telegramId:$("admin-id").value.trim()})}); $("admin-id").value=""; await load(); } catch(error) { status(error.message,true); } });
async function initialize() {
  try {
    const session=await api("/admin/session");
    $("admin-app").hidden=!session.authenticated;
    $("login-screen").hidden=session.authenticated;
    $("logout").hidden=session.adminId!=="web-admin";
    if(session.authenticated) await load();
    else if(!session.passwordConfigured) $("login-error").textContent="Вход в браузере ещё не настроен. Откройте /admin через бота.";
  } catch(error) { $("login-screen").hidden=false; $("login-error").textContent=error.message; }
}
$("login-form").addEventListener("submit",async event=>{
  event.preventDefault(); const button=$("login-button"); button.disabled=true; $("login-error").textContent="";
  try { await api("/admin/login",{method:"POST",body:JSON.stringify({password:$("admin-password").value})}); $("admin-password").value=""; await initialize(); }
  catch(error) { $("login-error").textContent=error.message; }
  finally { button.disabled=false; }
});
$("logout").addEventListener("click",async()=>{ try { await api("/admin/logout",{method:"POST",body:"{}"}); $("admin-app").hidden=true; $("login-screen").hidden=false; } catch(error) { status(error.message,true); } });
initialize();
setInterval(() => { if (!document.hidden && !$("admin-app").hidden && !$("reply-dialog").open) load(); }, 20000);
