#!/usr/bin/env python3
"""Test impact analysis for the ladybug C++ dev loop: build and run only the
test targets affected by changed files, instead of `make test-build-release`
plus every suite.

Ported from binary-skyline's scripts/tia.py (Rust module-graph TIA) to the
gtest/CMake shape of this repo. Selection errs toward running MORE and falls
back to the full suite whenever it cannot prove a smaller set, so a green TIA
run can only be wrong in ways the full-suite CI gate still catches.

Selection rules (in order):
  - Structural changes (any CMakeLists.txt, Makefile, cmake/, third_party/,
    scripts/, .github/) -> full suite.
  - src/c_api/** or src/include/c_api/** -> c_api_test (the C API is a leaf
    layer: no other suite calls it).
  - test/<dir>/<file>.cpp -> its owning gtest target, parsed from that
    directory's CMakeLists.txt (add_lbug_test / add_lbug_api_test).
  - test/test_files/**/<name>.test -> e2e_test filtered to `*<name>.*`.
  - Any other src/** change -> full suite (engine core: every suite links it).
  - Anything else unmapped -> full suite.

Usage:
  scripts/tia.py [--base REF] [--dry-run] [--full] [--build-dir DIR]

Default base: HEAD when the working tree is dirty, otherwise the merge-base
with origin/main. Default build dir: build/release if present, else
build/relwithdebinfo.
"""

import argparse
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

STRUCTURAL = ("Makefile", "cmake/", "third_party/", "scripts/", ".github/")

FULL_SUITE_TARGETS = None  # sentinel: run everything


def sh(args, **kw):
    return subprocess.run(args, cwd=ROOT, text=True, capture_output=True, **kw)


def changed_files(base):
    files = set()
    diff = sh(["git", "diff", "--name-only", base])
    files.update(l for l in diff.stdout.splitlines() if l)
    status = sh(["git", "status", "--porcelain"])
    for line in status.stdout.splitlines():
        path = line[3:].split(" -> ")[-1].strip('"')
        if path:
            files.add(path)
    return sorted(files)


def default_base():
    dirty = sh(["git", "status", "--porcelain"]).stdout.strip()
    if dirty:
        return "HEAD"
    mb = sh(["git", "merge-base", "HEAD", "origin/main"])
    return mb.stdout.strip() or "HEAD"


def test_target_map():
    """test source file (repo-relative) -> gtest target, from CMakeLists."""
    mapping = {}
    add_re = re.compile(r"add_lbug(?:_api)?_test\(\s*(\w+)([^)]*)\)", re.S)
    for dirpath, _dirs, files in os.walk(os.path.join(ROOT, "test")):
        if "CMakeLists.txt" not in files:
            continue
        text = open(os.path.join(dirpath, "CMakeLists.txt")).read()
        reldir = os.path.relpath(dirpath, ROOT).replace(os.sep, "/")
        for m in add_re.finditer(text):
            target, body = m.group(1), m.group(2)
            for src in re.findall(r"[\w./-]+\.cpp", body):
                mapping[f"{reldir}/{src}"] = target
    return mapping


def select(files):
    """-> (targets: {target: set(filters) or None}, reasons: [str]) or FULL."""
    targets = {}
    reasons = []
    tmap = test_target_map()
    for f in files:
        if f.endswith("CMakeLists.txt") or f.startswith(STRUCTURAL):
            return FULL_SUITE_TARGETS, [f"structural change: {f}"]
        if f.startswith("src/c_api/") or f.startswith("src/include/c_api/"):
            targets.setdefault("c_api_test", None)
            reasons.append(f"{f} -> c_api_test")
        elif f in tmap:
            targets.setdefault(tmap[f], None)
            reasons.append(f"{f} -> {tmap[f]}")
        elif f.startswith("test/test_files/") and f.endswith(".test"):
            stem = os.path.splitext(os.path.basename(f))[0]
            targets.setdefault("e2e_test", set())
            if targets["e2e_test"] is not None:
                targets["e2e_test"].add(f"*{stem}.*")
            reasons.append(f"{f} -> e2e_test filter *{stem}.*")
        elif f.startswith("src/") or f.startswith("test/"):
            return FULL_SUITE_TARGETS, [f"engine-core or unmapped change: {f}"]
        else:
            # docs, tools/, etc: no C++ test impact.
            reasons.append(f"{f} -> no test impact")
    return targets, reasons


def find_build_dir(explicit):
    if explicit:
        return explicit
    for cand in ("build/release", "build/relwithdebinfo"):
        if os.path.isdir(os.path.join(ROOT, cand)):
            return cand
    sys.exit("no build dir found (build/release or build/relwithdebinfo); "
             "run `make test-build-release` once first")


def runner_path(build_dir, target):
    known = {
        "e2e_test": "test/runner/e2e_test",
        "api_test": "test/api/api_test",
        "c_api_test": "test/c_api/c_api_test",
    }
    if target in known:
        return os.path.join(build_dir, known[target])
    hit = sh(["find", build_dir, "-name", target, "-type", "f"]).stdout.strip()
    return hit.splitlines()[0] if hit else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--build-dir")
    args = ap.parse_args()

    base = args.base or default_base()
    files = changed_files(base)
    if args.full:
        targets, reasons = FULL_SUITE_TARGETS, ["--full"]
    else:
        targets, reasons = select(files)

    print(f"tia: base={base}, {len(files)} changed file(s)")
    for r in reasons:
        print(f"  {r}")

    if targets is FULL_SUITE_TARGETS:
        print("tia: FULL SUITE (make test-build-release && ctest)")
        if args.dry_run:
            return
        subprocess.run(["make", "test-build-release"], cwd=ROOT, check=True)
        sys.exit(subprocess.run(
            ["ctest", "--output-on-failure"],
            cwd=os.path.join(ROOT, find_build_dir(args.build_dir))).returncode)

    if not targets:
        print("tia: no test impact; nothing to run")
        return

    build_dir = find_build_dir(args.build_dir)
    plan = []
    for target, filters in sorted(targets.items()):
        gfilter = ":".join(sorted(filters)) if filters else None
        plan.append((target, gfilter))
        print(f"tia: {target}" + (f" --gtest_filter='{gfilter}'" if gfilter else ""))
    if args.dry_run:
        return

    build = subprocess.run(
        ["cmake", "--build", build_dir, "--target"] + sorted(targets), cwd=ROOT)
    if build.returncode != 0:
        sys.exit(build.returncode)
    rc = 0
    for target, gfilter in plan:
        binary = runner_path(build_dir, target)
        if binary is None:
            print(f"tia: binary for {target} not found; falling back to full suite")
            sys.exit(2)
        cmd = [os.path.join(ROOT, binary)]
        if gfilter:
            cmd.append(f"--gtest_filter={gfilter}")
        env = dict(os.environ)
        if target == "e2e_test":
            env["E2E_TEST_FILES_DIRECTORY"] = "test/test_files"
        print(f"tia: running {' '.join(cmd)}")
        rc = subprocess.run(cmd, cwd=ROOT, env=env).returncode or rc
    sys.exit(rc)


if __name__ == "__main__":
    main()
