const $ = id => document.getElementById(id);

function element(tag, text, className) {
  const el = document.createElement(tag);
  el.textContent = text;
  if (className) el.className = className;
  return el;
}

const names = {loaded: "كلمة مشحونة", opinion: "رأي", unsourced: "دون مصدر"};

function showAnalysis(text, data) {
  const spans = [];
  for (const item of [...data.items].sort((a, b) => b.phrase.length - a.phrase.length)) {
    const start = text.indexOf(item.phrase), end = start + item.phrase.length;
    if (start >= 0 && spans.every(s => end <= s.start || start >= s.end))
      spans.push({start, end, type: item.type});
  }
  let last = 0;
  const parts = [];
  for (const s of spans.sort((a, b) => a.start - b.start)) {
    parts.push(text.slice(last, s.start), element("mark", text.slice(s.start, s.end), s.type));
    last = s.end;
  }
  parts.push(text.slice(last));
  $("marked").replaceChildren(...parts);
  const notes = data.items.map(i => {
    const li = document.createElement("li");
    li.append(element("strong", i.phrase), element("span", names[i.type], `kind ${i.type}`),
              element("p", i.reason || ""));
    return li;
  });
  $("notes").replaceChildren(...(notes.length ? notes :
    [element("li", "لم تُرصد عبارات منحازة واضحة، ولا يعني ذلك بالضرورة أن الخبر محايد.")]));
  $("neutral").textContent = data.neutral_version || "";
  $("result").hidden = false;
}

// Arabic letters instead of %D8%A7 codes. A badly encoded address is shown as it is.
function readable(url) { try { return decodeURI(url); } catch { return url; } }

function showCheck(data) {
  $("answer").textContent = data.links.length ? data.answer :
    "غير مؤكد: لم يُعثر على رابط من مصدر موثوق، ولا يعني ذلك أن الخبر كاذب.";
  $("links").replaceChildren(...data.links.filter(u => /^https?:\/\//.test(u)).map(url => {
    const li = document.createElement("li"), a = element("a", new URL(url).hostname.replace(/^www\./, ""));
    a.href = url; a.target = "_blank"; a.rel = "noopener noreferrer"; a.dir = "ltr";
    li.append(a, element("small", readable(url)));
    return li;
  }));
  $("check").hidden = false;
}

async function run(path, waiting, show) {
  const text = $("text").value.trim();
  $("error").hidden = true;
  $("result").hidden = $("check").hidden = true;
  $("loader-text").textContent = waiting;
  $("loader").hidden = false;
  $("analyse").disabled = $("verify").disabled = true;
  try {
    const response = await fetch(path, {
      method: "POST", headers: headers(), body: JSON.stringify({text})
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error);
    show(data, text);
  } catch (error) {
    $("error").textContent = error.message;
    $("error").hidden = false;
  } finally {
    $("loader").hidden = true;
    $("analyse").disabled = $("verify").disabled = false;
  }
}
$("analyse").onclick = () => run("/api/analyse", "جارٍ تحليل الصياغة.", (data, text) => showAnalysis(text, data));
$("verify").onclick = () => run("/api/verify", "جارٍ البحث في المصادر. قد يستغرق ذلك دقيقة ونصف الدقيقة.", showCheck);

// ---- Pro subscription (bank transfer, approved by hand) ----
// The token lives in this browser only. Storage can be blocked (private windows), so every
// access is wrapped and the page still works without it.
function getToken() { try { return localStorage.getItem("proToken") || ""; } catch { return ""; } }
function setToken(token) {
  try { token ? localStorage.setItem("proToken", token) : localStorage.removeItem("proToken"); } catch {}
}
function headers() {
  const h = {"Content-Type": "application/json"}, token = getToken();
  if (token) h["X-Pro-Token"] = token;
  return h;
}
function showError(message) { $("error").textContent = message; $("error").hidden = false; }

function drawPro(me) {
  const active = me.state === "active";
  $("pro-on").hidden = !active;
  $("renew-note").hidden = !me.renewing;
  $("pro-pending").hidden = me.state !== "pending";
  $("pro-rejected").hidden = me.state !== "rejected";
  if (active) $("until").textContent = new Date(me.expires * 1000).toLocaleDateString("ar");
  $("pay-title").textContent = active ? "تجديد الاشتراك" : "الاشتراك بتحويل بنكي";
  $("pay").hidden = me.state === "pending" || me.renewing;
  $("token-show").textContent = getToken() || "لا يوجد رمز حتى الآن.";
  $("limits").textContent = active
    ? "Pro: يتيح لك 100 تحليل و50 عملية تحقق يومياً."
    : "نسخة تجريبية: لكل مستخدم نحو 5 تحليلات و3 عمليات تحقق يومياً.";
}

async function refreshPro() {
  try {
    const me = await (await fetch("/api/me", {headers: headers()})).json();
    if (getToken() && me.state === "none") setToken("");  // unknown token: forget it
    if (!me.payments && !me.pro) return;  // payments not set up: keep the box hidden
    const price = `${Number(me.price).toLocaleString("ar")} جنيه`;
    $("price").textContent = $("price2").textContent = price;
    $("days").textContent = me.days;
    $("bank").textContent = me.bank;
    $("account").textContent = me.account;
    $("holder").textContent = me.holder;
    $("pro").hidden = false;
    drawPro(me);
  } catch {}
}

$("order-form").onsubmit = async event => {
  event.preventDefault();
  $("error").hidden = true;
  const button = event.target.querySelector("button");
  button.disabled = true;
  try {
    const response = await fetch("/api/order", {method: "POST", headers: headers(), body: JSON.stringify({
      name: $("o-name").value, contact: $("o-contact").value, reference: $("o-ref").value})});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error);
    setToken(data.token);
    event.target.reset();
    await refreshPro();
  } catch (error) { showError(error.message); }
  finally { button.disabled = false; }
};
$("token-save").onclick = async () => {
  setToken($("token-input").value.trim());
  $("token-input").value = "";
  await refreshPro();
  if (!getToken()) showError("هذا الرمز غير صحيح.");
};
refreshPro();
