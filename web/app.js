const $ = (id) => document.getElementById(id);
const people = {alex: "Alex Rivera", sam: "Sam Patel", morgan: "Morgan Lee"};
const choices = ["Outlook email", "Store phone"];
const labels = {
  reference: "Upstream reference", customer: "Customer display name", email: "Email",
  phone: "Phone", date: "Delivery date", communicated: "Last date shared with customer",
  promo_end: "Promotion end", last_interest: "Latest customer interest",
  future_date: "Customer-stated purchase date"
};
let selected = null;
let snapshot = null;
let current = null;

function el(tag, text = "", attrs = {}) {
  const node = document.createElement(tag);
  node.textContent = text;
  Object.entries(attrs).forEach(([key, value]) => node.setAttribute(key, value));
  return node;
}

function notice(text = "") {
  $("notice").textContent = text;
  $("notice").hidden = !text;
}

async function api(path, data) {
  const headers = {"X-Demo-Role": $("actor").value};
  const options = {headers};
  if (data !== undefined) {
    headers["Content-Type"] = "application/json";
    Object.assign(options, {method: "POST", body: JSON.stringify(data)});
  }
  const response = await fetch(`/api/${path}`, options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error);
  return result;
}

function input(name, label, value = "", type = "text") {
  const wrapper = el("label", label, {class: "field"});
  wrapper.append(el("input", "", {name, value, type, maxlength: "200"}));
  return wrapper;
}

function select(name, label, options) {
  const wrapper = el("label", label, {class: "field"});
  const menu = el("select", "", {name});
  options.forEach(([value, label]) => menu.append(el("option", label, {value})));
  wrapper.append(menu);
  return wrapper;
}

function menu(name, label, values) {
  return select(name, label, values.map(value => [value, value]));
}

function checkbox(name, label) {
  const wrapper = el("label");
  wrapper.append(el("input", "", {type: "checkbox", name}), ` ${label}`);
  return wrapper;
}

function form(fields, label, submit) {
  const node = el("form");
  const button = el("button", label, {type: "submit"});
  node.append(...fields, button);
  node.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(node));
    node.querySelectorAll("input[type=checkbox]").forEach(box => {data[box.name] = box.checked;});
    button.disabled = true;
    notice();
    try { await submit(data); }
    catch (error) { notice(error.message); }
    finally { button.disabled = false; }
  });
  return node;
}

function section(label, node, open = false) {
  const details = el("details");
  details.open = open;
  details.append(el("summary", label), node);
  $("detail").append(details);
  return details;
}

function channels(caseData) {
  return choices.filter((choice, index) => index === 0 ? caseData.email : caseData.phone);
}

function renderList() {
  const due = snapshot.cases.filter(item => item.reasons.length);
  $("summary").textContent = `${due.length} need attention · ${snapshot.as_of}`;
  const list = $("view").value === "due" ? due : snapshot.cases;
  const cards = list.map(item => {
    const card = el("button", "", {class: "case", type: "button", "aria-current": String(item.id === selected)});
    card.append(el("span", `${item.customer} · ${item.reference || `Case ${item.id}`}`),
                el("span", `${item.kind} · ${people[item.owner]} · ${item.status.replaceAll("_", " ")}`, {class: "meta"}));
    item.reasons.forEach(reason => card.append(el("span", reason, {class: "reason"})));
    card.onclick = () => refresh(item.id, true).catch(error => notice(error.message));
    return card;
  });
  $("cases").replaceChildren(...cards.length ? cards : [el("p", "No cases in this view.")]);
}

async function refresh(id = selected, clear = false) {
  if (clear) notice();
  const role = $("actor").value;
  const next = await api("cases");
  if (role !== $("actor").value) return;
  snapshot = next;
  selected = next.cases.some(item => item.id === id) ? id : null;
  current = selected ? await api(`cases/${selected}`) : null;
  if (role !== $("actor").value) return;
  $("new-case").hidden = role === "morgan";
  renderList();
  renderDetail();
}

function caseFields(kind, values = {}, intake = false) {
  const keys = [...(intake ? ["customer"] : []), "reference", "email", "phone",
    ...(kind === "order" ? ["date", "communicated"] : ["promo_end", "last_interest", "future_date"])];
  return keys.map(key => input(key, labels[key], values[key] || "",
    ["date", "communicated", "promo_end", "last_interest", "future_date"].includes(key) ? "date" : "text"));
}

function newCase(kind = "order") {
  selected = null;
  notice();
  renderList();
  $("detail").replaceChildren(el("h2", "New case"));
  const picker = menu("kind", "Case type", ["order", "quote"]);
  picker.firstElementChild.value = kind;
  picker.onchange = () => newCase(picker.firstElementChild.value);
  $("detail").append(form([picker, ...caseFields(kind, {}, true)], "Register case", async data => {
    const result = await api("cases", data);
    await refresh(result.id);
    notice("Case registered.");
  }));
}

function supervisor() {
  const advisors = Object.entries(people).filter(([id]) => id !== "morgan");
  section("Coverage assignments", form([
    el("p", snapshot.coverage.map(item => `${people[item.covering]} covers ${people[item.owner]}`).join(" · ") || "No active assignments."),
    select("owner", "Case owner", advisors),
    select("covering", "Covering advisor", [["", "End coverage"], ...advisors])
  ], "Save coverage", async data => {await api("coverage", data); await refresh(); notice("Coverage updated.");}), true);
  section("Follow-up policy", form([
    el("p", `Version ${snapshot.policy.version} · ${snapshot.policy.lead_days} days before delivery`),
    input("lead_days", "Days before delivery", snapshot.policy.lead_days, "number"),
    input("rationale", "Reason for change")
  ], "Approve threshold", async data => {await api("policy", data); await refresh(); notice("Policy approved.");}));
}

function displayHistory(caseData) {
  const history = el("ul");
  caseData.history.forEach(event => {
    const detail = Object.entries(event.detail).filter(([, value]) => value !== "" && value !== null)
      .map(([key, value]) => `${key.replaceAll("_", " ")}: ${typeof value === "object" ? JSON.stringify(value) : value}`).join(" · ");
    history.append(el("li", `${event.at} · ${people[event.actor]} · ${event.action.replaceAll("_", " ")} · ${detail}`));
  });
  section("Case history", history);
  const exportButton = el("button", "Export case history", {class: "secondary", type: "button"});
  exportButton.onclick = () => {
    const href = URL.createObjectURL(new Blob([JSON.stringify({
      case_id: caseData.id, source_reference: caseData.reference, history: caseData.history
    }, null, 2)], {type: "application/json"}));
    const link = el("a", "", {href, download: `case-${caseData.id}-history.json`});
    link.click();
    setTimeout(() => URL.revokeObjectURL(href), 1000);
  };
  $("detail").append(exportButton);
}

function renderDetail() {
  const panel = $("detail");
  panel.replaceChildren();
  if (!current) {
    panel.append(el("h2", $("actor").value === "morgan" ? "Supervisor workspace" : "Case workspace"),
                 el("p", "Select a case to see its source record and history."));
    if ($("actor").value === "morgan") supervisor();
    return;
  }

  const item = current;
  panel.append(el("h2", `${item.customer} · ${item.reference || "Unlinked case"}`),
               el("p", `Case ${item.id} · ${people[item.owner]} · ${item.status.replaceAll("_", " ")}`));
  if (item.draft) panel.append(el("p", `Draft status · ${item.draft.state}`, {class: "draft-status"}));
  if (item.reasons.length) {
    const reasons = el("ul");
    item.reasons.forEach(reason => reasons.append(el("li", reason)));
    panel.append(reasons);
  }
  const record = el("dl");
  Object.keys(labels).filter(key => item[key]).concat(item.concern ? ["concern"] : [])
    .forEach(key => record.append(el("dt", labels[key] || "Open concern"), el("dd", item[key])));
  section("Source record", record);
  displayHistory(item);
  if ($("actor").value === "morgan" || item.status === "closed") return;

  const save = (action) => async (data) => {
    const result = await api(`cases/${item.id}`, {...data, action, version: item.version});
    await refresh(item.id);
    if (result.outcome === "Channel failed") notice("Channel failure logged. Any draft remains pending.");
    else if (result.duplicate_acknowledged) notice("Repeat outreach logged with acknowledgment.");
    else notice("Case updated.");
  };

  const available = channels(item);
  if (item.previous) {
    const event = item.previous;
    panel.append(el("p", `Earlier outreach today · ${people[event.actor]} · ${event.detail.channel} · ${event.at}`, {class: "warning"}));
  }

  const pending = item.draft?.state === "draft";
  if (pending) {
    const editor = el("textarea", item.draft.body, {name: "body", maxlength: "1500", "aria-label": "Editable draft"});
    const fields = [el("p", `Candidate for ${item.draft.channel}. Review the wording before using it externally.`), editor,
      el("input", "", {type: "hidden", name: "channel", value: item.draft.channel}),
      el("input", "", {type: "hidden", name: "use_draft", value: "true"}),
      ...outreachFields(item)];
    const container = el("div");
    container.append(form(fields, "Log simulated draft outreach", data => save("outreach")({...data, use_draft: true})),
                     form([], "Discard draft", save("discard")));
    section("Review draft", container, true);
  } else if (available.length) {
    section("AI drafting", form([menu("channel", "Approved channel", available)], "Generate draft", save("draft")), true);
  }
  if (available.length) section("Manual outreach", form([menu("channel", "Channel", available), ...outreachFields(item)],
    "Log simulated manual outreach", save("outreach")));
  else panel.append(el("p", "Add captured contact information to enable drafting and outreach.", {class: "warning"}));
  section("Update case fields", form(caseFields(item.kind, item), "Save case fields", save("update_fields")));
  if (item.kind === "order") {
    const action = item.concern ? "resolve_concern" : "concern";
    section(item.concern ? "Resolve concern" : "Record concern",
      form([input("note", "Concern or resolution note")], "Save concern update", save(action)));
  }
  const terminals = item.kind === "order" ? ["resolved"] : ["recaptured", "lost"];
  section("Close case", form([menu("terminal", "Disposition", terminals), input("note", "Reason"),
    ...(item.kind === "quote" ? [input("order_ref", "Linked order reference if recaptured")] : [])],
    "Record disposition and close", save("close")));
}

function outreachFields(item) {
  return [menu("outcome", "Outcome", ["Reached", "No answer", "Resolved", "Escalated", "Channel failed"]),
    input("note", "Note required for resolution, escalation or failure"),
    ...(item.kind === "order" && item.date ? [checkbox("confirm_date", "Customer confirmed the current delivery date")] : []),
    ...(item.previous ? [checkbox("acknowledge", "I reviewed the earlier attempt and confirm this repeat")] : [])];
}

$("actor").onchange = () => refresh(null, true).catch(error => notice(error.message));
$("view").onchange = renderList;
$("new-case").onclick = () => newCase();
refresh().catch(error => notice(error.message));

// Update worklist badges without replacing an advisor's unsaved form.
setInterval(async () => {
  const role = $("actor").value;
  try {
    const latest = await api("cases");
    if (role === $("actor").value) {
      snapshot = latest;
      renderList();
    }
  } catch (error) {
    notice(error.message);
  }
}, 60000);
