# libFuzzer targets. Opt-in: configure with -DBUILD_FUZZERS=TRUE and a clang
# that ships the libFuzzer runtime (AppleClang does not; on macOS use Homebrew
# LLVM via -DCMAKE_C_COMPILER/-DCMAKE_CXX_COMPILER). Combine with
# -DENABLE_ADDRESS_SANITIZER=TRUE and -DENABLE_RUNTIME_CHECKS=TRUE so the
# library under test is instrumented, not just the harness. See fuzz/README.md.
add_executable(fuzz_cypher_parser fuzz_cypher_parser.cpp)
target_link_libraries(fuzz_cypher_parser PRIVATE lbug)
target_compile_options(fuzz_cypher_parser PRIVATE -fsanitize=fuzzer)
target_link_options(fuzz_cypher_parser PRIVATE -fsanitize=fuzzer)
