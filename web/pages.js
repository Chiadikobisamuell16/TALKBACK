// What is different in the web version: the progress page, the voices, and a note when nothing can be saved.
const TEACHER = ["Google UK English Female", "Kate", "Serena", "Martha", "Stephanie", "Microsoft Sonia", "Microsoft Hazel", "Karen", "Moira", "Tessa", "Samantha"];
const WOMEN = ["Mara", "Rosa", "Ines", "Voss", "Edith"];
speakSimple = function (text, who, after) {
  speechSynthesis.cancel();
  const land = settings.accent === "american" ? /en[-_]US/i : /en[-_]GB/i, english = speechSynthesis.getVoices().filter(v => /^en/i.test(v.lang)), local = english.filter(v => land.test(v.lang)), all = local.length ? local : english, names = who ? VOICES[who][0] : TEACHER;
  const voice = names.map(n => all.filter(v => v.name.startsWith(n)).sort((a, b) => isNatural(b) - isNatural(a))[0]).find(Boolean);
  // A phone without these names has one voice for everybody: then the pitch makes the difference.
  const other = all[0], u = new SpeechSynthesisUtterance(text);
  if (voice || other) u.voice = voice || other;
  u.lang = (voice || other)?.lang.replace("_", "-") || "en-GB";
  u.rate = who ? VOICES[who][2] : .9;
  u.pitch = voice ? (isNatural(voice) || !who ? 1 : VOICES[who][1]) : !who || WOMEN.includes(who) ? 1.15 : .8;
  u.onstart = () => document.body.classList.add("talking");
  u.onend = u.onerror = e => { document.body.classList.remove("talking"); if (e.type === "end") after?.(); };
  speechSynthesis.speak(u);
};
speechSynthesis.getVoices();
pages.progress = function () {
  const p = info.play, lights = course.reduce((a, u, n) => a + Math.min(5, doneOf(n)), 0), strong = Object.values(p.memory).filter(m => m.step >= 3).length;
  const note = el("p", { role: "status", style: "margin-top:12px" }), box = el("textarea", { style: "min-height:96px;font-size:14px", placeholder: "Paste your progress code" });
  box.setAttribute("aria-label", "Progress code");
  const code = () => btoa(Array.from(new TextEncoder().encode(JSON.stringify(webGame())), b => String.fromCharCode(b)).join("")); // one by one: a long list of arguments fails
  const copy = el("button", { className: "big", type: "button", async onclick() { let text = ""; try { text = code(); await navigator.clipboard.writeText(text); note.textContent = "Copied. Paste the code into a note, so you can use it on another phone or computer."; } catch { box.value = text; box.select(); note.textContent = "Copy the code from the box, and keep it in a note."; } } }, "Copy my progress code");
  let sure = false;
  const use = el("button", { className: "big white", type: "button", onclick() {
    let g; try { g = JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(box.value.trim()), c => c.charCodeAt(0)))); if (!g?.points || !g.done || !g.memory || typeof g.points !== "object" || typeof g.done !== "object" || !Array.isArray(g.own)) throw 0; } catch { note.textContent = "This code is not complete. Copy all of it and try again."; return; }
    if (!sure) { sure = true; use.textContent = "Yes, replace my progress"; note.textContent = "This replaces the progress on this device. " + tap("Click again if you are sure."); return; }
    webSave(g); load(); scrollTo(0, 0);
  } }, "Use this code");
  return [...title("Your progress", WEB.works ? "Your progress is saved in this browser, on this device only." : "This browser does not save your progress. Turn off private browsing, or copy your progress code before you close the page."),
    el("div", { className: "numbers" }, ...[[p.streak, "Day streak"], [p.total, "Points"], [lights, "Windows lit"], [Object.keys(p.memory).length, "Words met"], [strong, "Words you know well"], [p.own.length, "Favourites"]].map(([n, t]) => el("div", {}, el("b", {}, n), t))),
    el("h2", {}, "Voices"), accentPicker(), el("h2", {}, "How Talkback looks"), el("div", { className: "tabs" }, ...[["auto", "Automatic"], ["light", "Light"], ["dark", "Dark"]].map(([id, text]) => { const b = el("button", { type: "button", onclick: () => setSettings({ look: id }).then(draw) }, text); b.setAttribute("aria-pressed", settings.look === id); return b; })),
    el("h2", {}, "Keep your progress safe"), el("p", { style: "margin-bottom:16px" }, "If you clear your browser or change your phone, this code brings everything back."), el("div", { className: "row", style: "margin:0 0 16px" }, copy), box, el("div", { className: "row", style: "margin-top:12px" }, use), note,
    el("p", { className: "example", style: "margin-top:32px" }, "Many chapters and meanings were written with AI, and no teacher has checked them yet, so a small mistake is possible.")];
};
const plainHush = hush;
hush = function () { REC.now?.stop(); plainHush(); };
speak = async function (text, who, after) {
  if (text.startsWith("real:")) return sayReal(text.slice(5).split("|"), after);
  hush();
  const mine = voiceAsk;
  const played = await playRecorded(who ? `${who}: ${text}` : text, () => mine === voiceAsk); // the ready-made conversations have the characters' voices
  if (played === true) { if (mine === voiceAsk) after?.(); return; }
  if (played === false || mine !== voiceAsk) return;
  speakSimple(text, who, after);
};
const plainListen = listenButton;
listenButton = function (say) {
  setTimeout(() => { const found = REC.index?.[settings.accent]?.[say.join("")]; if (found) getFile(found[0]).catch(() => {}); });
  return plainListen(say);
};
const plainCard = wordCard;
wordCard = function (card, w) { // the small dictionary is general: Claude can explain the word in its own sentence
  plainCard(card, w);
  if (!w.general || !info.canTalk) return;
  const b = el("button", { className: "plain", type: "button", style: "margin-right:16px", async onclick() {
    b.disabled = true; b.textContent = "One moment…";
    try { const x = await aiMeaning(w.asked); if (card.isConnected) plainCard(card, x); } catch (e) { b.textContent = e.message; }
  } }, "Explain it in this sentence");
  card.lastChild.before(b);
};
pages.talk = function () {
  if (info.canTalk) {
    const list = choosePerson(), note = list.at(-1);
    note.textContent = "Claude, an AI, plays the characters and can make mistakes. It uses your own Claude account and asks you first. On a phone, use the microphone on the keyboard to speak. Please don't share private things.";
    return list;
  }
  const list = choosePerson(); list.at(-1).textContent = "To talk freely, in your own words, open this page in Claude and sign in. A free account is enough. The missions work without it.";
  return list;
};
const darkNow = matchMedia("(prefers-color-scheme: dark)");
applySettings = function () { // the page follows Claude's own theme, unless the visitor chooses one
  const claudeTheme = document.documentElement.dataset.theme, dark = settings.look === "dark" || (settings.look === "auto" && (claudeTheme ? claudeTheme === "dark" : darkNow.matches));
  document.documentElement.classList.toggle("dark", dark); document.body.classList.toggle("still", settings.still);
  nameButtons(dark);
};
new MutationObserver(() => applySettings()).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
async function openTalkback() {
  main.replaceChildren(el("div", { className: "sheet" }, el("h1", {}, "Opening Aldmouth…"), el("p", {}, "One moment, please.")));
  try {
    const get = f => fetch(f).then(r => { if (!r.ok) throw new Error(f); return r.json(); });
    const [c, g] = await Promise.all([get("course.json"), get("glossary.json")]);
    BUILT_IN = { course: c, glossary: g };
    REC.index = {}; get("audio-index.json").then(x => REC.index.british = x, () => {}); get("audio-index-us.json").then(x => REC.index.american = x, () => {}); // without it, the device reads
  } catch { main.replaceChildren(el("div", { className: "sheet" }, el("h1", {}, "Aldmouth did not open"), el("p", {}, "Check your internet, then reload the page."))); return; }
  await load();
  AI.ready.then(ok => { if (WEB.ai !== ok) { WEB.ai = ok; info.canTalk = ok; if (!L && !stay) draw(); } });
}
