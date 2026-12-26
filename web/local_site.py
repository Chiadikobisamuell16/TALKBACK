"""Talkback as a private website on this Mac: http://localhost:4800

It serves the same web version that friends get, but only to this Mac. Conversations go through Claude Code here,
and Whisper turns speech into text here. Progress stays in the browser, so it starts at zero and never touches
the learner's own files. Usage: local_site.py [--port N] [--open]
"""
import argparse
import json
import mimetypes
import os
import re
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

WEB = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(WEB, "site")
HOME = os.path.dirname(os.path.dirname(WEB))
sys.path.insert(0, os.path.dirname(WEB))
sys.dont_write_bytecode = True
import server  # noqa: E402

# On the real page, claude.ai gives the visitor "window.claude". Here this Mac does the same work.
BRIDGE = """<script>
window.talkbackLocal = { listens: __LISTENS__, fetch: window.fetch.bind(window) };
window.claude = { use: async name => name !== "sample" ? null : { json: async messages => {
  const r = await window.fetch("/local/claude", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ rules: messages[0].content, text: messages[1].content }) });
  if (!r.ok) throw { code: "failed" };
  return r.json();
} } };
{ // the microphone of the browser, as a 16 kHz recording for Whisper
  let now = null;
  const start = async () => {
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } }); }
    catch { throw new Error("The browser may not use your microphone. Click the icon next to the address, and allow it."); }
    const context = new AudioContext(), source = context.createMediaStreamSource(stream), node = context.createScriptProcessor(4096, 1, 1), parts = [];
    node.onaudioprocess = e => { const x = e.inputBuffer.getChannelData(0); parts.push(new Float32Array(x)); window.micLevel?.(Math.min(1, Math.sqrt(x.reduce((a, v) => a + v * v, 0) / x.length) * 8)); };
    source.connect(node); node.connect(context.destination);
    now = { stream, context, node, parts };
    return "ok";
  };
  const stop = async () => {
    if (!now) throw new Error("Nothing was recorded.");
    const { stream, context, node, parts } = now; now = null;
    node.disconnect(); stream.getTracks().forEach(t => t.stop()); window.micLevel?.(0);
    const length = parts.reduce((a, p) => a + p.length, 0), rate = context.sampleRate;
    const all = context.createBuffer(1, Math.max(1, length), rate); let at = 0;
    for (const p of parts) { all.copyToChannel(p, 0, at); at += p.length; }
    await context.close();
    const small = new OfflineAudioContext(1, Math.max(1, Math.ceil(length * 16000 / rate)), 16000), play = small.createBufferSource();
    play.buffer = all; play.connect(small.destination); play.start();
    const x = (await small.startRendering()).getChannelData(0), v = new DataView(new ArrayBuffer(44 + x.length * 2)), word = (i, s) => [...s].forEach((c, k) => v.setUint8(i + k, c.charCodeAt(0)));
    word(0, "RIFF"); v.setUint32(4, 36 + x.length * 2, true); word(8, "WAVEfmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
    v.setUint32(24, 16000, true); v.setUint32(28, 32000, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); word(36, "data"); v.setUint32(40, x.length * 2, true);
    x.forEach((s, i) => v.setInt16(44 + i * 2, Math.max(-1, Math.min(1, s)) * 32767, true));
    const bytes = new Uint8Array(v.buffer); let text = "";
    for (let i = 0; i < bytes.length; i += 8192) text += String.fromCharCode(...bytes.subarray(i, i + 8192));
    return btoa(text);
  };
  const kit = window.webkit || {};
  try { window.webkit = { ...kit, messageHandlers: { mic: { postMessage: m => m === "start" ? start() : m === "stop" ? stop() : Promise.resolve("") } } }; } catch { }
}
</script>
"""


class Site(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def allowed(self):
        """Only pages of this address, opened on this Mac, get an answer."""
        port = self.server.server_address[1]
        hosts = (f"localhost:{port}", f"127.0.0.1:{port}")
        return self.headers.get("Host") in hosts and self.headers.get("Origin") in (None, *("http://" + h for h in hosts))

    def send(self, status, body, kind="application/json", **extra):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        for name, value in extra.items():
            self.send_header(name.replace("_", "-"), value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if not self.allowed():
            return self.send(403, {"error": "Not allowed."})
        if path in ("/", "/index.html"):
            with open(os.path.join(SITE, "index.html"), encoding="utf-8") as f:
                page = f.read()
            listens = "true" if server.can_listen(HOME) else "false"
            return self.send(200, ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
                                   '<style>body{margin:0}img{max-width:100%}[hidden]{display:none!important}</style></head><body>\n'
                                   + BRIDGE.replace("__LISTENS__", listens) + page + "</body></html>").encode(), "text/html; charset=utf-8")
        full = os.path.realpath(os.path.join(SITE, path.lstrip("/")))
        if not full.startswith(os.path.realpath(SITE) + os.sep) or not os.path.isfile(full):
            return self.send(404, {"error": "Not found."})
        with open(full, "rb") as f:
            data = f.read()
        kind = mimetypes.guess_type(full)[0] or "application/octet-stream"
        part = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range") or "")
        if part and int(part[1]) < len(data):  # players ask for a part of a recording
            a, b = int(part[1]), min(int(part[2] or len(data)), len(data) - 1)
            return self.send(206, data[a:b + 1], kind, Accept_Ranges="bytes", Content_Range=f"bytes {a}-{b}/{len(data)}")
        self.send(200, data, kind, Accept_Ranges="bytes")

    do_HEAD = do_GET

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        if not self.allowed() or not self.headers.get("Origin") or size > 5_000_000:
            self.close_connection = True
            return self.send(403, {"error": "Not allowed."})
        body, kind = self.rfile.read(size), self.headers.get("Content-Type")
        try:
            if self.path == "/local/claude" and kind == "application/json" and size < 200_000:
                ask = json.loads(body)
                return self.send(200, server.ask_claude(str(ask["rules"]), str(ask["text"]), 110))
            if self.path == "/api/speech" and kind == "audio/wav" and size > 44:
                return self.send(200, {"text": server.listen(HOME, body)})
        except Exception:
            return self.send(500, {"error": "That did not work. Please try again."})
        self.send(404, {"error": "Not found."})

    def log_message(self, *_):
        pass


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=4800)
    p.add_argument("--open", action="store_true")
    a = p.parse_args()
    address = f"http://localhost:{a.port}"
    try:
        site = ThreadingHTTPServer(("127.0.0.1", a.port), Site)
    except OSError:
        print(f"Talkback is already open at {address}")
    else:
        print(f"Talkback is open at {address}\nOnly this Mac can open it. Close this window to stop it.", flush=True)
    if a.open:
        subprocess.run(["/usr/bin/open", address])
    if "site" in locals():
        try:
            site.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
