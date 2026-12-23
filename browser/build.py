"""Build a self-hosted worker from the same code exercised by the native CLIs."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import subprocess
from importlib import metadata
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "browser"
OUT = ROOT / "out"
TARGET = "wasm32-unknown-unknown"


def cmd(*args: str | Path, env: dict[str, str] | None = None) -> str:
    return subprocess.check_output(args, cwd=ROOT, text=True, env=env).strip()


def bundle_python(output: Path) -> list[str]:
    runtime = output / "pyodide"
    runtime.mkdir()
    source = ROOT / "node_modules/pyodide"
    version = json.loads((source / "package.json").read_text())["version"]
    if version != "314.0.8":
        raise ValueError("Review new runtime and third-party notices first")
    for file in (
        "pyodide.mjs",
        "pyodide.asm.mjs",
        "pyodide.asm.wasm",
        "pyodide-lock.json",
        "python_stdlib.zip",
    ):
        shutil.copyfile(source / file, runtime / file)
    notices = [
        f"Unmodified Pyodide {version}. Source https://github.com/pyodide/pyodide/tree/{version}",
        (HERE / "MPL-2.0.txt").read_text(),
        "CPython 3.14.2. Source https://github.com/python/cpython/tree/v3.14.2",
        (HERE / "PSF-LICENSE.txt").read_text(),
    ]
    requirements = (ROOT / "requirements.txt").read_text()
    with ZipFile(output / "examples.zip", "w") as z:

        def add(name: str, path: Path) -> None:
            z.writestr(ZipInfo(name), path.read_bytes(), compress_type=ZIP_DEFLATED)

        for lib in ("types", "core", "lib", "validation", "graph-api"):
            name = f"fjell-{lib}"
            module = name.replace("-", "_")
            package = metadata.distribution(name)
            url = json.loads(package.read_text("direct_url.json") or "{}")
            pin = url["vcs_info"]["commit_id"]
            if url["url"] != f"https://github.com/fjellgrunn/python-{lib}":
                raise ValueError("Unexpected source for " + name)
            if lib != "validation" and pin not in requirements:
                raise ValueError("Unpinned " + name)
            if lib == "validation" and not any(
                pin in req for req in metadata.requires("fjell-lib") or []
            ):
                raise ValueError("Unexpected validation version")
            notices.append(
                f"{name} https://github.com/fjellgrunn/python-{lib}/tree/{pin} (Apache-2.0)"
            )
            file = f"{module}/__init__.py"
            add("python/" + file, Path(package.locate_file(file)))
        add("python/team.py", ROOT / "python/team.py")
        add("python/bridge.py", ROOT / "python/bridge.py")
        add("fixtures/schema.sql", ROOT / "fixtures/schema.sql")
        for path in sorted((ROOT / "fixtures").glob("*.json")):
            add("fixtures/" + path.name, path)
    return notices


def portable_rust(output: Path, target_dir: Path) -> None:
    """Translate the same Rust entry point for browsers without working Wasm."""
    tools = ROOT / "node_modules/.bin"
    # The JS backend has no externref or multivalue ABI. Build dependencies
    # with the MVP calling convention and isolate them from the normal build.
    # A fixed linear memory keeps wasm-bindgen's typed views valid in JS, where
    # growing a translated memory would not detach the old ArrayBuffer.
    memory = 8 * 1024 * 1024
    cmd(
        "cargo",
        "rustc",
        "--locked",
        "--release",
        "--lib",
        "--target",
        TARGET,
        "--target-dir",
        target_dir,
        "--",
        "-C",
        f"link-arg=--initial-memory={memory}",
        "-C",
        f"link-arg=--max-memory={memory}",
        env={**os.environ, "CARGO_TARGET_WASM32_UNKNOWN_UNKNOWN_RUSTFLAGS": "-Ctarget-cpu=mvp"},
    )
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        raw = target_dir / TARGET / "release/fjell_example_team.wasm"
        # Rust's precompiled standard library advertises features beyond MVP.
        # Remove only the custom feature metadata for this translation so
        # bindgen does not emit a multivalue/externref interface. The actual
        # instruction stream is validated when wasm2js translates the module.
        cmd(tools / "wasm-opt", "--strip-target-features", raw, "-o", work / "module.wasm")
        cmd(
            "wasm-bindgen",
            "--target",
            "bundler",
            "--out-dir",
            work,
            "--no-typescript",
            "--out-name",
            "rust",
            work / "module.wasm",
        )
        binary = work / "rust_bg.wasm"
        cmd(
            tools / "wasm2js",
            binary,
            "--enable-bulk-memory",
            "--enable-sign-ext",
            "--enable-nontrapping-float-to-int",
            "--pedantic",
            "-o",
            work / "code.mjs",
        )
        # Bundle the unmodified bindgen loader against the ES module generated
        # from the binary. There is no eval, compiler or wasm dependency at run time.
        (work / "code.mjs").replace(binary)
        cmd(
            tools / "esbuild",
            work / "rust.js",
            "--bundle",
            "--format=esm",
            "--loader:.wasm=js",
            "--target=es2020",
            "--minify",
            "--outfile=" + str(output / "rust-portable.mjs"),
        )


def bundle_rust(output: Path) -> list[str]:
    cmd("cargo", "build", "--locked", "--release", "--lib", "--target", TARGET)
    cargo = json.loads(
        cmd(
            "cargo",
            "metadata",
            "--locked",
            "--format-version",
            "1",
            "--filter-platform",
            TARGET,
        )
    )
    path = Path(cargo["target_directory"]) / TARGET / "release/fjell_example_team.wasm"
    cmd(
        "wasm-bindgen",
        "--target",
        "web",
        "--out-dir",
        output,
        "--no-typescript",
        "--out-name",
        "rust",
        path,
    )
    portable_rust(output, Path(cargo["target_directory"]) / "portable")
    digest = hashlib.sha256((output / "rust_bg.wasm").read_bytes()).digest()
    integrity = "sha256-" + base64.b64encode(digest).decode("ascii")
    runtime = (HERE / "rust-runtime.mjs").read_text()
    for marker in ("__WASM_INTEGRITY__", "__LEDGER_FIXTURE__"):
        if runtime.count(marker) != 1:
            raise ValueError(f"Expected one {marker} marker")
    ledger = {
        name: json.loads((ROOT / "fixtures" / f"ledger-{name}.json").read_text())
        for name in ("items", "query")
    }
    if [r["key"]["kt"] for r in ledger["items"]] != [
        "account",
        "statement",
        "entry",
        "entry",
        "merchant",
    ]:
        raise ValueError("Review the browser checks for the revised ledger fixture")
    runtime = runtime.replace("__WASM_INTEGRITY__", integrity)
    fixture = json.dumps(ledger, separators=(",", ":"))
    (output / "rust-runtime.mjs").write_text(runtime.replace("__LEDGER_FIXTURE__", fixture))
    binaryen = ROOT / "node_modules/binaryen"
    version = json.loads((binaryen / "package.json").read_text())["version"]
    notices = [
        f"Rust JS build translated by Binaryen {version} https://github.com/WebAssembly/binaryen",
        (binaryen / "LICENSE").read_text(),
    ]
    seen = set()
    for dep in sorted(cargo["packages"], key=lambda p: p["name"]):
        folder = Path(dep["manifest_path"]).parent
        texts = []
        for file in sorted(folder.glob("LICENSE*")) + sorted(folder.glob("COPYING*")):
            if file.is_file():
                content = file.read_text(encoding="utf-8").strip()
                if content not in seen:
                    seen.add(content)
                    texts.append(content)
        notices.append(
            f"{dep['name']} {dep['version']} {dep['license']} {dep.get('repository') or ''}"
        )
        notices.extend(texts)
    return notices


def main() -> None:
    with TemporaryDirectory() as tmp:
        output = Path(tmp)
        cmd(
            ROOT / "node_modules/.bin/esbuild",
            "browser/entry.js",
            "--bundle",
            "--format=esm",
            "--target=es2022",
            "--minify",
            "--outfile=" + str(output / "typescript.mjs"),
        )
        shutil.copyfile(HERE / "worker.mjs", output / "worker.mjs")
        revision = (ROOT / "typescript/vendor/graph-api/COMMIT").read_text().strip()
        notices = [
            "Fjell example-team https://github.com/fjellgrunn/example-team",
            "Fjell Graph API https://github.com/fjellgrunn/graph-api/tree/" + revision,
            (ROOT / "LICENSE").read_text(),
        ]
        notices += bundle_python(output)
        notices += bundle_rust(output)
        (output / "THIRD_PARTY.txt").write_text("\n\n".join(notices).rstrip() + "\n")
        hashes = {
            p.relative_to(output).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(output.rglob("*"))
            if p.is_file()
        }
        (output / "manifest.json").write_text(
            json.dumps(hashes, indent=2, sort_keys=True) + "\n"
        )
        if OUT.exists():
            if not (OUT / "manifest.json").is_file() or OUT.is_symlink():
                raise ValueError("Unmanaged output")
            shutil.rmtree(OUT)
        shutil.copytree(output, OUT)
        print(f"Built {len(hashes)} files in {OUT}")


if __name__ == "__main__":
    main()
