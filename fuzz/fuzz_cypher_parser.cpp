#include <cstddef>
#include <cstdint>
#include <string_view>

#include "common/exception/exception.h"
#include "parser/parser.h"

// libFuzzer entry point for the Cypher parser: arbitrary bytes go in as a query
// string. A lbug::common::Exception is the expected reject path for invalid
// input; anything else that escapes — a crash, an assertion, a sanitizer
// report, or a non-lbug exception type — is a finding.
extern "C" int LLVMFuzzerTestOneInput(const uint8_t* data, size_t size) {
    try {
        auto statements = lbug::parser::Parser::parseQuery(
            std::string_view(reinterpret_cast<const char*>(data), size));
        (void)statements;
    } catch (const lbug::common::Exception&) {
        // Rejected input: expected.
    }
    return 0;
}
