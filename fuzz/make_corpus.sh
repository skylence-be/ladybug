#!/bin/sh
# Build a Cypher seed corpus for fuzz_cypher_parser from the e2e test
# statements (one seed file per distinct statement, libFuzzer layout).
set -eu
root="$(cd "$(dirname "$0")/.." && pwd)"
out="${1:-$root/fuzz/corpus/cypher}"
mkdir -p "$out"
grep -rh -- '^-STATEMENT' "$root/test/test_files" |
    sed 's/^-STATEMENT //' | sort -u | head -2000 |
    awk -v dir="$out" '{ file = sprintf("%s/seed-%05d", dir, NR); print > file; close(file) }'
echo "wrote $(ls "$out" | wc -l | tr -d ' ') seeds to $out"
