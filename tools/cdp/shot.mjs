const [title, out] = process.argv.slice(2);
const tabs = await (await fetch("http://localhost:8080/json")).json();
const ws = new WebSocket(tabs.find(x => x.title === title).webSocketDebuggerUrl);
ws.onopen = () => ws.send(JSON.stringify({id:1, method:"Page.captureScreenshot", params:{format:"png"}}));
ws.onmessage = async m => { const r = JSON.parse(m.data); if (r.id===1){ (await import("fs")).writeFileSync(out, Buffer.from(r.result.data,"base64")); process.exit(0);} };
