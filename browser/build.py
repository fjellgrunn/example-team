"""Build a self-hosted worker from the same code exercised by the native CLIs."""

from __future__ import annotations

import hashlib
import json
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


def cmd(*args: str | Path) -> str:
    return subprocess.check_output(args, cwd=ROOT, text=True).strip()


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
    notices = []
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
