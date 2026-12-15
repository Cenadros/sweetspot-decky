// uso: node eval.mjs <titulo-de-pestaña> <expresión JS>
const [title, expr] = process.argv.slice(2);
const tabs = await (await fetch("http://localhost:8080/json")).json();
const t = tabs.find(x => x.title === title);
const ws = new WebSocket(t.webSocketDebuggerUrl);
ws.onopen = () => ws.send(JSON.stringify({id:1, method:"Runtime.evaluate", params:{expression:expr, returnByValue:true, awaitPromise:true}}));
ws.onmessage = m => { const r = JSON.parse(m.data); if (r.id===1){ console.log(JSON.stringify(r.result.result.value ?? r.result, null, 1)); process.exit(0);} };
