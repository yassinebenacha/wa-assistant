// WhatsApp assistant: Meta Cloud API webhook + Gemini (free tier). Node 18+, no dependencies.
const http = require("http"), fs = require("fs"), url = require("url");
const { VERIFY_TOKEN, WA_TOKEN, PHONE_NUMBER_ID, GEMINI_API_KEY, OWNER_NUMBER, PORT = 3000 } = process.env;
const GEMINI_MODEL = process.env.GEMINI_MODEL || "gemini-2.5-flash"; // check current free model name in AI Studio
const SYSTEM = fs.readFileSync(__dirname + "/system_prompt.md", "utf8");
const DB = __dirname + "/data.json";
const db = fs.existsSync(DB) ? JSON.parse(fs.readFileSync(DB, "utf8")) : { chats: {}, leads: [], seen: [] };
const save = () => fs.writeFileSync(DB, JSON.stringify(db));
const digits = s => (s || "").replace(/\D/g, "");

async function sendWA(to, text) {
  const r = await fetch(`https://graph.facebook.com/v21.0/${PHONE_NUMBER_ID}/messages`, {
    method: "POST",
    headers: { Authorization: `Bearer ${WA_TOKEN}`, "Content-Type": "application/json" },
    body: JSON.stringify({ messaging_product: "whatsapp", to, type: "text", text: { body: text.slice(0, 4000) } }),
  });
  if (!r.ok) console.error("WA send failed", r.status, await r.text());
}

async function askGemini(sender, text, isOwner) {
  const h = (db.chats[sender] ||= []);
  h.push({ role: "user", parts: [{ text }] });
  const ctx = `\n\n# RUNTIME CONTEXT\nSender number: ${sender}. Mode by number: ${isOwner ? "OWNER MODE" : "DEMO MODE (prospect)"}.\nTools are NOT connected: say so in one line when asked for Gmail/Calendar/GitHub. When a lead is ready, end your reply with a line starting with NEW LEAD: and the fields.`;
  const r = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${GEMINI_MODEL}:generateContent`, {
    method: "POST",
    headers: { "x-goog-api-key": GEMINI_API_KEY, "Content-Type": "application/json" },
    body: JSON.stringify({ systemInstruction: { parts: [{ text: SYSTEM + ctx }] }, contents: h.slice(-20) }),
  });
  if (!r.ok) { console.error("Gemini", r.status, await r.text()); h.pop(); return "Desole, probleme technique. Reessayez dans une minute."; }
  const j = await r.json();
  const out = j.candidates?.[0]?.content?.parts?.map(p => p.text).join("") || "Je ne sais pas, je vais verifier.";
  h.push({ role: "model", parts: [{ text: out }] });
  save();
  return out;
}

async function handle(msg) {
  if (db.seen.includes(msg.id)) return;           // dedupe retries
  db.seen = [...db.seen.slice(-200), msg.id];
  const from = msg.from;
  const isOwner = digits(from) === digits(OWNER_NUMBER); // identity by number only
  if (msg.type !== "text") return sendWA(from, "Ecrivez-moi un message texte svp (notes vocales bientot).");
  const reply = await askGemini(from, msg.text.body, isOwner);
  const lead = reply.split("\n").find(l => l.startsWith("NEW LEAD:"));
  if (lead && !isOwner) {                          // notify owner; the 24h window needs the owner to have messaged the bot recently
    db.leads.push({ at: new Date().toISOString(), from, lead }); save();
    await sendWA(OWNER_NUMBER, lead);
  }
  await sendWA(from, reply.split("\n").filter(l => !l.startsWith("NEW LEAD:")).join("\n").trim() || reply);
}

http.createServer((req, res) => {
  const u = url.parse(req.url, true);
  if (u.pathname !== "/webhook") { res.writeHead(200); return res.end("ok"); }
  if (req.method === "GET") {
    if (u.query["hub.mode"] === "subscribe" && u.query["hub.verify_token"] === VERIFY_TOKEN) { res.writeHead(200); return res.end(u.query["hub.challenge"]); }
    res.writeHead(403); return res.end();
  }
  let body = ""; req.on("data", c => body += c);
  req.on("end", () => {
    res.writeHead(200); res.end("ok");              // ack fast
    try {
      const v = JSON.parse(body).entry?.[0]?.changes?.[0]?.value;
      for (const m of v?.messages || []) handle(m).catch(e => console.error(e));
    } catch (e) { console.error("bad payload", e); }
  });
}).listen(PORT, () => console.log("listening", PORT));
// TODO before real clients: verify X-Hub-Signature-256 with the app secret; per-client prompt/profile storage.
