"""Include license texts of all resolved WebAssembly dependencies."""

import json
from pathlib import Path
from subprocess import check_output
import argparse


def write(folder):
    here = Path(__file__).resolve().parent
    metadata = json.loads(
        check_output(
            [
                "cargo",
                "metadata",
                "--locked",
                "--offline",
                "--format-version=1",
                "--filter-platform",
                "wasm32-unknown-unknown",
            ],
            cwd=here,
        )
    )
    toolchain = (
        Path(check_output(["rustc", "--print", "sysroot"], text=True).strip()) / "share/doc/rust"
    )
    lines = [
        "ReproCheck • Rust WebAssembly reader",
        (here.parents[1] / "LICENSE").read_text(),
        "Rust standard library • See COPYRIGHT-library.html",
        (toolchain / "licenses/MIT.txt").read_text(),
    ]
    for pkg in metadata["packages"]:
        if pkg["source"] is None:
            continue
        folder_crate = Path(pkg["manifest_path"]).parent
        files = sorted(
            p
            for p in folder_crate.iterdir()
            if p.is_file()
            and p.name.lower().startswith(("license", "licence", "copying", "notice", "copyright"))
        )
        if not files:
            raise ValueError(pkg["name"])
        lines.append(f"{pkg['name']} {pkg['version']}   {pkg['license']}")
        lines.extend(p.read_text() for p in files)
    (folder / "THIRD-PARTY.txt").write_text("\n\n".join(lines))
    (folder / "COPYRIGHT-library.html").write_bytes(
        (toolchain / "COPYRIGHT-library.html").read_bytes()
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    write(ap.parse_args().folder)
