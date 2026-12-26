let BUILT_IN = null; // the course and the small dictionary, loaded with the page
// The web version has no server. This file does the same work inside the browser and keeps the progress there.
const WEB = { key: "talkback", memory: null, works: true, ai: !!window.claude };
const waitDays = { 1: 1, 2: 6, 3: 14, 4: 30, 5: 60 };
const gemsFor = { lesson: 3, perfect: 5, new: 3, talk: 3, write: 3, rush: 2, boats: 2, video: 5, mission: 5, quests: 5 };
const shopItems = { sea: ["colour", 15], mint: ["colour", 15], rose: ["colour", 15], violet: ["colour", 30], flower: ["extra", 10], moustache: ["extra", 20], pirate: ["hat", 40], space: ["hat", 80] };
const localDay = (add = 0) => { const d = new Date(); d.setHours(12, 0, 0, 0); d.setDate(d.getDate() + add); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
function webGame() {
  let saved = null;
  try { saved = JSON.parse(localStorage.getItem(WEB.key)); } catch { WEB.works = false; }
  saved = saved && typeof saved === "object" && !Array.isArray(saved) ? saved : WEB.memory || {};
  return { points: {}, done: {}, weak: {}, best: 0, memory: {}, own: [], acts: {}, errors: [], settings: {}, gems: 0, bought: [], wearing: {}, marks: {}, chapters: [], ...saved };
}
function webSave(g) {
  WEB.memory = g;
  try { localStorage.setItem(WEB.key, JSON.stringify(g)); WEB.works = true; } catch { WEB.works = false; }
}
function webPlay(g = webGame()) {
  let count = 0, back = g.points[localDay()] ? 0 : -1;
  while (g.points[localDay(back)]) { count++; back--; }
  return { today: g.points[localDay()] || 0, total: Object.values(g.points).reduce((a, b) => a + b, 0), streak: count, done: g.done, weak: g.weak, best: g.best, memory: g.memory, own: g.own, acts: g.acts[localDay()] || {}, errors: g.errors, settings: g.settings, gems: g.gems, bought: g.bought, wearing: g.wearing, marks: g.marks };
}
function webRemember(memory, word, right) {
  const today = localDay(), old = memory[word] || { step: 0, last: "", next: "" };
  if (right && (old.last === today || old.next > today)) return;
  const step = right ? Math.min(5, old.step + 1) : 0;
  memory[word] = { step, last: today, next: localDay(right ? waitDays[step] : 1) };
}
function webLesson({ unit = null, number = 0, points = 0, missed = [], known = [], rush = 0, act = "", errors = [], mended = [], mark = "", score = 0 }) {
  const g = webGame(), today = localDay();
  let gems = gemsFor[act] || 0;
  if (number === 6 && unit !== "course-jump") { gems = 10; if ((g.done[unit] || 0) >= 6) points = gems = 0; }
  const acts = g.acts[today] || {}, right = [...new Set(known)].filter(w => !missed.includes(w));
  if (act === "quests" && acts.quests) points = gems = 0;
  g.gems += gems;
  if (act) acts[act] = (acts[act] || 0) + 1;
  acts.words = (acts.words || 0) + right.length;
  g.acts = { [today]: acts };
  g.points[today] = (g.points[today] || 0) + points;
  for (const w of known) { if ((g.weak[w] || 0) > 1) g.weak[w]--; else delete g.weak[w]; }
  for (const w of missed) g.weak[w] = Math.min(5, (g.weak[w] || 0) + 2);
  for (const e of g.errors) if (mended.includes(e.id)) e.mended = true;
  for (const e of errors) {
    const old = g.errors.find(x => x.ask === e.ask && x.right === e.right), id = Math.max(0, ...g.errors.map(x => x.id)) + 1;
    if (old) g.errors.splice(g.errors.indexOf(old), 1);
    g.errors.push({ ...e, id, date: today, times: (old ? old.times : 0) + 1 });
  }
  g.errors = g.errors.slice(-500);
  const story = new Set([...BUILT_IN.course.units.flatMap(u => u.words), ...g.chapters.flatMap(u => u.words), ...Object.values(BUILT_IN.course.more).flat(), ...g.own].map(w => w.word));
  for (const w of new Set(missed)) if (story.has(w)) webRemember(g.memory, w, false);
  for (const w of right) if (story.has(w)) webRemember(g.memory, w, true);
  g.best = Math.max(g.best, rush);
  if (mark) g.marks[mark] = Math.max(g.marks[mark] || 0, score);
  if (unit) g.done[unit] = Math.max(g.done[unit] || 0, number);
  webSave(g);
  return { ...webPlay(g), newGems: gems };
}
function webMeaning(word) {
  const w = word.toLowerCase().replace(/’/g, "'"), tries = [w, w.replace(/'s$|s'$/, ""), w.replace(/ies$/, "y"), w.replace(/es$/, ""), w.replace(/s$/, ""), w.replace(/ing$/, ""), w.replace(/ing$/, "e"), w.replace(/ed$/, ""), w.replace(/d$/, "")];
  const taught = [...BUILT_IN.course.units.flatMap(u => u.words), ...Object.values(BUILT_IN.course.more).flat()];
  for (const t of tries) {
    const own = taught.find(x => x.word.toLowerCase() === t);
    if (own) return own;
    if (Object.hasOwn(BUILT_IN.glossary, t)) { const [base, say, meaning] = BUILT_IN.glossary[t]; return { word: base, say, meaning, example: "", general: true }; }
  }
  return null;
}
async function webAnswer(path, body) {
  if (path === "/api/course") { const c = structuredClone(BUILT_IN.course); c.units.push(...structuredClone(webGame().chapters)); return c; }
  if (path === "/api/data") return { today: "", wordsDate: "", words: [], reviews: [], units: [], mistakes: [], step: null, days: [], sundays: [], play: webPlay(), canListen: !!window.talkbackLocal?.listens, canTalk: WEB.ai, voices: false, onPhone: true, phone: null };
  if (path === "/api/lesson") return webLesson(body);
  if (path === "/api/settings") { const g = webGame(); g.settings = { look: body.look, still: body.still, accent: body.accent }; webSave(g); return webPlay(g); }
  if (path === "/api/own") {
    const g = webGame(); g.own = g.own.filter(w => w.word !== body.word);
    if (body.keep) g.own.push({ word: body.word, say: body.say || "", meaning: body.meaning, example: body.example, seen: body.seen || "", date: localDay() });
    webSave(g); return webPlay(g);
  }
  if (path === "/api/shop") {
    const g = webGame(), [slot, price] = shopItems[body.item];
    if (!g.bought.includes(body.item)) { if (g.gems < price) throw new Error("You need more gems. Finish a lesson to get some."); g.gems -= price; g.bought.push(body.item); g.wearing[slot] = body.item; }
    else if (g.wearing[slot] === body.item) delete g.wearing[slot]; else g.wearing[slot] = body.item;
    webSave(g); return webPlay(g);
  }
  if (path === "/api/meaning") {
    const m = webMeaning(body.word);
    if (m) return m.general ? { ...m, asked: body } : m;
    if (!WEB.ai) throw new Error(`I don't have a meaning for "${body.word}" yet.`);
    return aiMeaning(body);
  }
  if (path === "/api/talk") return aiTalk(body);
  if (path === "/api/debrief") return aiDebrief(body);
  if (path === "/api/write") return aiWrite(body);
  if (path === "/api/chapter") return aiChapter(body);
  if (path === "/api/order") return aiOrder(body);
  throw new Error("This is not in the web version.");
}
const askServer = async (path, options) => {
  if (path === "/api/speech" && window.talkbackLocal) return window.talkbackLocal.fetch(path, options); // only on the private local website
  try { const answer = await webAnswer(path, options?.body ? JSON.parse(options.body) : null); return { ok: true, json: async () => answer }; }
  catch (e) { return { ok: false, json: async () => ({ error: e.message }) }; }
};
