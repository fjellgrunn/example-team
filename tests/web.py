"""Compare all browser engines with the native Node process without a remote service."""

from __future__ import annotations

import json
import os
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from contract import ENGINES, ROOT, cases, output
from playwright.sync_api import sync_playwright

AGENTS = {
    "ios16": "iPhone; CPU iPhone OS 16_4 like Mac OS X) AppleWebKit/605.1.15",
    "safari17": "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15",
    "safari18": "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.4 Safari/605.1.15",
}


class Quiet(SimpleHTTPRequestHandler):
    def script(self, source):
        body = source.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/javascript")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        # Test-only routes with the same relative imports as the real worker.
        # Never add a fault switch or a request-controlled import to the product.
        profile = self.path.split("/", 2)[1]
        if profile in AGENTS:
            self.path = self.path.removeprefix("/" + profile)
            if self.path == "/worker.mjs?runtime=rust":
                self.script(
                    "Object.defineProperty(navigator,'userAgent',{value:"
                    + json.dumps(AGENTS[profile])
                    + "});\n"
                    + (ROOT / "out/worker.mjs").read_text()
                )
                return
        if self.path == "/disabled/worker.mjs?runtime=rust":
            self.script(
                "Object.defineProperty(self,'WebAssembly',{value:undefined});\n"
                + (ROOT / "out/worker.mjs").read_text()
            )
            return
        if self.path == "/ledger/rust.js":
            self.script("""
              import init, { execute as rust } from '../rust.js';
              export default init;
              export function execute(input) {
                const request = JSON.parse(input);
                const data = JSON.parse(rust(input));
                if (request.task === 'ledger' && request.query) {
                  const entries = data.edges.statements.nodes[0].edges.entries;
                  if (!request.directory)
                    entries.nodes[0].edges.merchant.nodes.push({fields:{name:'leak'}});
                  else if (entries.nextOffset !== null)
                    entries.nextOffset = null;
                  else
                    entries.nodes.length = 0;
                }
                return JSON.stringify(data);
              }
            """)
            return
        if self.path in {"/partial/rust.js", "/trap/rust.js"}:
            fault = (
                "throw new WebAssembly.RuntimeError('fixture');"
                if self.path == "/trap/rust.js"
                else "data.match.edges.appearances.nodes.pop();"
            )
            self.script(
                """
              import init, { execute as rust } from '../rust.js';
              export default init;
              export function execute(input) {
                const data = JSON.parse(rust(input));
                if (JSON.parse(input).changes) { %s }
                return JSON.stringify(data);
              }
            """
                % fault
            )
            return
        if self.path.startswith(("/disabled/", "/partial/", "/trap/", "/ledger/")):
            self.path = "/" + self.path.split("/", 2)[2]
        super().do_GET()

    def log_message(self, *_):
        pass


BATCH = """async ({language,inputs,prefix='',engines=[],errors=[]}) => {
 const worker = new Worker(prefix+'worker.mjs?runtime='+language,{type:'module'});
 const result=[];
 try {
   for(const [id,request] of inputs.entries()){
     const message = await new Promise((ok,fail)=>{
       const alarm=setTimeout(()=>fail(Error('Timeout')),60000);
       worker.onmessage=event=>{clearTimeout(alarm);ok(event.data)};
       worker.onerror=event=>{clearTimeout(alarm);fail(Error(event.message))};
       worker.postMessage({id,request});
     });
     if(message.id!==id || message.error!==(errors[id]||undefined) ||
       (!message.error && (message.language!==language ||
         (engines[id] && message.engine!==engines[id])))) {
       throw Error(language+' request '+id+' failed: '+(message.error||message.engine||'invalid response'));
     }
     result.push(message.error || message.result);
   }
   return result;
 } finally {worker.terminate()}
}"""


def check_ledger_recovery(page):
    # The four startup probes and the first real read all succeed. Only the
    # next ledger read is damaged. The result must be checked before display.
    for fault in ("empty entries", "truncated page", "denied merchant"):
        query = json.loads((ROOT / "fixtures/ledger-query.json").read_text())
        if fault == "truncated page":
            query["expand"]["statements"]["expand"]["entries"]["limit"] = 1
        request = {"task": "ledger", "query": query, "directory": fault != "denied merchant"}
        commands = [{"task": "ledger"}, request, {"task": "ledger", "owner": False}]
        actual = page.evaluate(
            BATCH,
            {
                "language": "rust",
                "prefix": "ledger/",
                "inputs": commands,
                "engines": ["wasm", "rust-js", "rust-js"],
            },
        )
        assert actual == [output([*ENGINES["typescript"], "--json"], req) for req in commands]
        print(f"Recovered from {fault} before displaying the ledger.", flush=True)


def check_rust(page, inputs, expected):
    check_ledger_recovery(page)
    for profile, engine in (
        ("ios16", "rust-js"),
        ("safari17", "rust-js"),
        ("safari18", "wasm"),
    ):
        commands = [{"task": "ledger"}, {"task": "team"}]
        assert page.evaluate(
            BATCH,
            {
                "language": "rust",
                "prefix": profile + "/",
                "inputs": commands,
                "engines": [engine, engine],
            },
        ) == [expected[inputs.index(req)] for req in commands]
        print(f"Compatibility rule for {profile} selected {engine}.", flush=True)
    # Test identical inputs without a Wasm host. Repeated requests and a full
    # command log exercise the fixed buffer in the translated build.
    for prefix, engine in (("disabled/", "rust-js"), ("", "wasm")):
        requests = inputs * 2
        results = page.evaluate(
            BATCH,
            {
                "language": "rust",
                "prefix": prefix,
                "inputs": requests,
                "engines": [engine] * len(requests),
            },
        )
        assert results == expected * 2, engine
        budget = json.loads((ROOT / "fixtures/ledger-query.json").read_text())
        budget["expand"]["statements"]["limit"] = 50
        budget["expand"]["statements"]["expand"]["entries"]["limit"] = 50
        invalid = {"task": "ledger", "query": {"root": "invalid"}}
        limited = {"task": "ledger", "query": budget}
        assert page.evaluate(
            BATCH,
            {
                "language": "rust",
                "prefix": prefix,
                "inputs": [invalid, limited, {"task": "ledger"}],
                "engines": [None, None, engine],
                "errors": ["INVALID_QUERY", "BUDGET"],
            },
        ) == ["INVALID_QUERY", "BUDGET", expected[inputs.index({"task": "ledger"})]]
        print(
            f"{engine}: {len(requests)} matching queries plus validation and budget", flush=True
        )
    for fault in ("partial", "trap"):
        commands = [
            {"task": "ledger"},
            {"task": "team", "changes": [], "directory": False},
            {"task": "team", "changes": []},
        ]
        actual = page.evaluate(
            BATCH,
            {
                "language": "rust",
                "prefix": f"{fault}/",
                "inputs": commands,
                "engines": ["wasm", "rust-js", "rust-js"],
            },
        )
        assert actual == [output([*ENGINES["typescript"], "--json"], req) for req in commands]
        print(f"Recovered from {fault} without returning an incomplete match.", flush=True)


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
        result = page.evaluate(
            BATCH,
            {
                "language": language,
                "inputs": inputs,
                "engines": ["wasm"] * len(inputs) if language == "rust" else [],
            },
        )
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
    check_rust(page, inputs, expected)
    for profile in ("ios16", "safari17"):
        assert not any(url.endswith("/" + profile + "/rust_bg.wasm") for _, url in urls)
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
