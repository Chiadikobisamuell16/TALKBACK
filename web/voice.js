// The recorded voice of the teacher. Everything else is read by the voice of the phone or computer.
const REC = { index: null, sounds: new Map(), files: new Map(), context: null, now: null };
function wakeSound() { try { REC.context ||= new (window.AudioContext || window.webkitAudioContext)(); if (REC.context.state !== "running") REC.context.resume(); } catch { /* then the device reads */ } }
for (const e of ["pointerdown", "touchend", "keydown"]) addEventListener(e, wakeSound, { capture: true, passive: true }); // phones allow sound only after a touch
function getFile(name) { // the story opens: its sound starts to load before anybody asks for it
  if (!REC.files.has(name)) {
    const p = fetch(`audio/${name}.mp4`).then(r => { if (!r.ok) throw new Error("no sound"); return r.arrayBuffer(); });
    REC.files.set(name, p); p.catch(() => REC.files.delete(name));
    if (REC.files.size > 3) REC.files.delete(REC.files.keys().next().value);
  }
  return REC.files.get(name);
}
function pack(name) {
  if (!REC.sounds.has(name)) {
    const p = getFile(name).then(b => new Promise((ok, no) => REC.context.decodeAudioData(b.slice(0), ok, no))); // decoding empties the buffer, so it gets a copy
    REC.sounds.set(name, p); p.catch(() => REC.sounds.delete(name));
    if (REC.sounds.size > 6) REC.sounds.delete(REC.sounds.keys().next().value);
  }
  return REC.sounds.get(name);
}
async function playRecorded(text, isMine) { // true when it was played to the end, false when it was stopped, null when there is no recording
  const found = REC.index?.[settings.accent]?.[text];
  if (!found) return null;
  wakeSound();
  if (!REC.context) return null;
  let sound; try { sound = await pack(found[0]); } catch { return null; }
  if (!isMine()) return false;
  if (REC.context.state !== "running") { try { await Promise.race([REC.context.resume(), new Promise(r => setTimeout(r, 400))]); } catch { /* checked next */ } if (REC.context.state !== "running") return null; }
  return new Promise(done => {
    const s = REC.context.createBufferSource(); s.buffer = sound; s.connect(REC.context.destination);
    let ended = false; const finish = whole => { if (!ended) { ended = true; REC.now = null; document.body.classList.remove("talking"); done(whole); } };
    s.onended = () => finish(true); REC.now = { stop() { finish(false); try { s.stop(); } catch { /* it had ended */ } } };
    document.body.classList.add("talking"); s.start(0, found[1], found[2]);
  });
}
