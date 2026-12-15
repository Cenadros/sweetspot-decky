// usage: node eval.mjs <tab-title> <JS expression>
// <tab-title> "BigPicture" matches the Game Mode UI tab in any Steam language. CDP_PORT overrides 8080
// (e.g. an SSH tunnel to another handheld).
const [title, expr] = process.argv.slice(2);
const port = process.env.CDP_PORT || "8080";
const tabs = await (await fetch(`http://localhost:${port}/json`)).json();
const t = title === "BigPicture"
  ? tabs.find(x => /Big\s?Picture/i.test(x.title))
  : tabs.find(x => x.title === title);
if (!t) { console.error(`no CEF tab "${title}"`); process.exit(2); }
const ws = new WebSocket(t.webSocketDebuggerUrl);
ws.onopen = () => ws.send(JSON.stringify({id:1, method:"Runtime.evaluate", params:{expression:expr, returnByValue:true, awaitPromise:true}}));
ws.onmessage = m => { const r = JSON.parse(m.data); if (r.id===1){ console.log(JSON.stringify(r.result.result.value ?? r.result, null, 1)); process.exit(0);} };
