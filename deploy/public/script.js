const $ = id => document.getElementById(id);
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;

// 3D rotating globe of dots in the background
const canvas = $("stars"), ctx = canvas.getContext("2d");
const dots = Array.from({length: 260}, (_, i) => {
  const y = 1 - (i / 259) * 2, r = Math.sqrt(1 - y * y), a = i * 2.39996;
  return [Math.cos(a) * r, y, Math.sin(a) * r];
});
function resize() { canvas.width = innerWidth; canvas.height = innerHeight; if (calm) draw(0); }
function draw(t) {
  const size = Math.max(canvas.width, canvas.height) * 0.45, a = t * 0.00012;
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  for (const [x, y, z] of dots) {
    const rx = x * Math.cos(a) - z * Math.sin(a), rz = x * Math.sin(a) + z * Math.cos(a);
    const scale = 2.5 / (2.5 - rz);
    ctx.fillStyle = `rgba(140,200,255,${0.15 + (rz + 1) * 0.2})`;
    ctx.beginPath();
    ctx.arc(canvas.width / 2 + rx * size * scale, canvas.height / 2 + y * size * scale, 1.6 * scale, 0, 7);
    ctx.fill();
  }
  if (!calm) requestAnimationFrame(draw);
}
addEventListener("resize", resize);
resize();
if (!calm) requestAnimationFrame(draw);

// Card tilts toward the mouse
const card = document.querySelector(".tilt");
card.addEventListener("mousemove", e => {
  if (calm) return;
  const box = card.getBoundingClientRect();
  const x = (e.clientX - box.left) / box.width - 0.5, y = (e.clientY - box.top) / box.height - 0.5;
  card.style.transform = `perspective(900px) rotateY(${x * 6}deg) rotateX(${-y * 6}deg)`;
});
card.addEventListener("mouseleave", () => card.style.transform = "");

function element(tag, text, className) {
  const el = document.createElement(tag);
  el.textContent = text;
  if (className) el.className = className;
  return el;
}

const names = {loaded: "كلمة مشحونة", opinion: "رأي", unsourced: "بدون مصدر"};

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
  const notes = data.items.map(i => element("li", `${names[i.type]}: ${i.phrase} — ${i.reason || ""}`));
  $("notes").replaceChildren(...(notes.length ? notes :
    [element("li", "ما لقيت عبارات واضحة. دا ما بيضمن إن الخبر محايد.")]));
  $("neutral").textContent = data.neutral_version || "";
  $("result").hidden = false;
}

function showCheck(data) {
  $("answer").textContent = data.links.length ? data.answer :
    "غير مؤكد: ما لقيت رابط من مصدر موثوق. دا ما معناه إن الخبر كذب.";
  $("links").replaceChildren(...data.links.filter(u => /^https?:\/\//.test(u)).map(url => {
    const li = document.createElement("li"), a = element("a", url);
    a.href = url; a.target = "_blank"; a.rel = "noopener noreferrer"; a.dir = "ltr";
    li.append(a);
    return li;
  }));
  $("check").hidden = false;
}

async function run(path, show) {
  const text = $("text").value.trim();
  $("error").hidden = true;
  $("result").hidden = $("check").hidden = true;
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
$("analyse").onclick = () => run("/api/analyse", (data, text) => showAnalysis(text, data));
$("verify").onclick = () => run("/api/verify", showCheck);

// ---- Pro subscription (card through Stripe, or bank transfer approved by hand) ----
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
  $("manage").hidden = !(active && me.card);
  $("card").hidden = !me.card_on || active || me.state === "pending";
  $("pay").hidden = !me.bank_on || me.state === "pending" || me.renewing || (active && me.card);
  $("token-show").textContent = getToken() || "ما عندك رمز لسه.";
  $("limits").textContent = active
    ? "Pro: لك 100 تحليل و50 عملية تحقق في اليوم."
    : "نسخة تجريبية: لكل مستخدم 5 تحليلات و3 عمليات تحقق في اليوم تقريباً.";
}

async function refreshPro() {
  try {
    const me = await (await fetch("/api/me", {headers: headers()})).json();
    if (getToken() && me.state === "none") setToken("");  // unknown token: forget it
    if (!me.payments && !me.pro) return;  // payments not set up: keep the box hidden
    if (me.bank_on) {
      const price = `${Number(me.price).toLocaleString("ar")} جنيه`;
      $("price").textContent = $("price2").textContent = price;
      $("days").textContent = me.days;
      $("bank").textContent = me.bank;
      $("account").textContent = me.account;
      $("holder").textContent = me.holder;
    }
    $("card-price").textContent = me.card_price;
    $("card-test").hidden = !me.test_mode;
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
  if (!getToken()) showError("الرمز دا ما معروف عندنا.");
};
async function post(path) {
  const response = await fetch(path, {method: "POST", headers: headers(), body: "{}"});
  const data = await response.json();
  if (!response.ok) throw new Error(data.error);
  return data;
}
$("card-pay").onclick = async () => {
  $("card-pay").disabled = true;
  try { location.href = (await post("/api/checkout")).url; }
  catch (error) { showError(error.message); $("card-pay").disabled = false; }
};
$("manage").onclick = async () => {
  try { location.href = (await post("/api/portal")).url; } catch (error) { showError(error.message); }
};

async function startPro() {
  // Back from Stripe with ?session_id=...: swap it for a Pro token.
  const session = new URLSearchParams(location.search).get("session_id");
  if (session) {
    history.replaceState(null, "", location.pathname);
    try {
      const response = await fetch("/api/claim", {method: "POST", headers: headers(),
        body: JSON.stringify({session_id: session})});
      const data = await response.json();
      if (!response.ok) throw new Error(data.error);
      setToken(data.token);
    } catch (error) { showError(error.message); }
  }
  await refreshPro();
}
startPro();
