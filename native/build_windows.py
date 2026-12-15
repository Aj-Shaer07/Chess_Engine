"""Build in place with 64-bit CPython and the Zig C++ compiler."""
from pathlib import Path
import subprocess
import sys
import sysconfig

import pybind11


def main():
    root = Path(__file__).resolve().parents[1]
    lib = Path(sys.base_prefix) / "libs" / f"python{sys.version_info.major}{sys.version_info.minor}.lib"
    if not lib.exists():
        raise SystemExit(f"Missing CPython import library: {lib}")
    subprocess.run([
        sys.executable, "-m", "ziglang", "c++", "-std=c++17", "-O3", "-DNDEBUG",
        "-shared", "-I" + pybind11.get_include(), "-I" + sysconfig.get_path("include"),
        str(lib), "native/bindings.cpp", "-o", "_evergreen.pyd",
    ], cwd=root, check=True)


if __name__ == "__main__":
    main()
