"""Compare all browser engines with the native Node process without a remote service."""

from __future__ import annotations

import os
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from contract import ENGINES, ROOT, cases, output
from playwright.sync_api import sync_playwright


class Quiet(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        super().do_GET()

    def log_message(self, *_):
        pass


BATCH = """async ({language,inputs}) => {
 const worker = new Worker('worker.mjs?runtime='+language,{type:'module'});
 const result=[];
 try {
   for(const [id,request] of inputs.entries()){
     const message = await new Promise((ok,fail)=>{
       const alarm=setTimeout(()=>fail(Error('Timeout')),60000);
       worker.onmessage=event=>{clearTimeout(alarm);ok(event.data)};
       worker.onerror=event=>{clearTimeout(alarm);fail(Error(event.message))};
       worker.postMessage({id,request});
     });
     if(message.error || message.id!==id || message.language!==language) {
       throw Error(language+' request '+id+' failed: '+JSON.stringify(message));
     }
     result.push(message.result);
   }
   return result;
 } finally {worker.terminate()}
}"""


def check(browser, origin, inputs, expected):
    page = browser.new_page()
    urls = []
    failed = []
    page.on("response", lambda r: failed.append(r.url) if r.status >= 400 else None)
    page.on("request", lambda req: urls.append((req.method, req.url)))
    page.on(
        "console",
        lambda msg: (
            print("console", msg.text[:240], flush=True)
            if msg.type in {"warning", "error"}
            else None
        ),
    )
    page.on("pageerror", lambda e: print("browser", e, flush=True))
    page.goto(origin)
    for language in ENGINES:
        result = page.evaluate(BATCH, {"language": language, "inputs": inputs})
        assert len(result) == len(expected)
        for index, (actual, native) in enumerate(zip(result, expected, strict=True)):
            assert actual == native, (index, language)
        if language == "python":
            league = next(r for r in result if isinstance(r, dict) and r.get("revision") == 2)
            (verified,) = page.evaluate(
                BATCH,
                {
                    "language": language,
                    "inputs": [{"task": "roundtrip", "items": league["items"]}],
                },
            )
            assert verified["items"] == league["items"]
            assert verified["match"] == league["match"]
            assert len(verified["registrations"]) == 9
            print(f"SQLite {verified['sqlite']} round trip matched", flush=True)
        print(f"{language}: {len(inputs)} cases match", flush=True)
    assert all(method == "GET" and url.startswith(origin) for method, url in urls), urls
    assert not failed, failed
    page.close()


def main(names):
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(ROOT / "out")))
    origin = f"http://127.0.0.1:{server.server_port}/"
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        inputs = list(cases())
        expected = [output([*ENGINES["typescript"], "--json"], req) for req in inputs]
        with sync_playwright() as pw:
            for name in names:
                browser = getattr(pw, name).launch(
                    executable_path=os.environ.get("FJELL_BROWSER_" + name.upper())
                )
                print(name, browser.version, flush=True)
                check(browser, origin, inputs, expected)
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == "__main__":
    main(sys.argv[1:] or ["chromium", "firefox", "webkit"])
