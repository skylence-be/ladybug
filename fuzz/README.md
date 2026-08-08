# Fuzzing

libFuzzer harnesses for parser-facing surfaces. Everything here is opt-in and
never part of a normal build.

## Targets

- `fuzz_cypher_parser` — feeds arbitrary bytes to `parser::Parser::parseQuery`.
  A `lbug::common::Exception` is the expected reject path; crashes, assertion
  failures, sanitizer reports, and non-lbug exception types are findings.

Planned follow-up: a CSV reader target. The CSV readers currently require a
`FileInfo` + client context, so a buffer-backed shim is needed before they can
be driven per-input at fuzzing speed.

## Build (macOS example)

AppleClang does not ship the libFuzzer runtime; use Homebrew LLVM:

```sh
cmake -B build/fuzz -G Ninja -DCMAKE_BUILD_TYPE=RelWithDebInfo \
  -DCMAKE_C_COMPILER=/opt/homebrew/opt/llvm/bin/clang \
  -DCMAKE_CXX_COMPILER=/opt/homebrew/opt/llvm/bin/clang++ \
  -DBUILD_FUZZERS=TRUE -DENABLE_ADDRESS_SANITIZER=TRUE \
  -DENABLE_RUNTIME_CHECKS=TRUE .
cmake --build build/fuzz --target fuzz_cypher_parser
```

## Run

```sh
./fuzz/make_corpus.sh                 # seeds from the e2e test statements
mkdir -p fuzz/findings
ASAN_OPTIONS=detect_container_overflow=0 \
  build/fuzz/fuzz/fuzz_cypher_parser -max_len=4096 -timeout=5 \
  -artifact_prefix=fuzz/findings/ fuzz/corpus/cypher
```

Crash artifacts land in `fuzz/findings/`; reproduce with
`ASAN_OPTIONS=detect_container_overflow=0 fuzz_cypher_parser <artifact>`.

## Build/run gotchas (macOS, resolved)

- **`detect_container_overflow=0` is required.** libFuzzer's own runtime is not
  ASan-instrumented; when it shares `std::string`/`std::vector` with the
  instrumented library (it does, reading the corpus dir) ASan reports a bogus
  `container-overflow` inside `fuzzer::ListFilesInDirRecursive` before fuzzing
  even starts. This is the documented ASan/uninstrumented-STL false positive,
  not a finding.
- **zstd + ASan link fix.** `third_party/zstd` compiles its workspace-poisoning
  `__asan_*` calls without `extern "C"`; as C++ the names mangle and the link
  against the ASan runtime fails with undefined `__asan_poison_memory_region`.
  `third_party/zstd/CMakeLists.txt` defines `ZSTD_ASAN_DONT_POISON_WORKSPACE`
  (zstd's official opt-out) to disable that optional internal hardening.

## Findings to date

- Invalid UTF-8 (`COM\xff\xff=TT]`) made `Parser::parseQuery` leak
  `antlr4::IllegalArgumentException` — an antlr type, not a
  `lbug::common::Exception` — across its `LBUG_API` boundary, reaching
  `std::terminate` in any caller that catches only the documented lbug
  hierarchy. Fixed at the parser boundary (converted to `ParserException`);
  regression tests in `test/binder/binder_test.cpp`.
