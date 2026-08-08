#include "binder/binder.h"
#include "binder/visitor/confidential_statement_analyzer.h"
#include "common/exception/parser.h"
#include "graph_test/private_graph_test.h"
#include "parser/parser.h"

namespace lbug {
namespace testing {

TEST_F(EmptyDBTest, ConfidentialStatementVisitor) {
    createDBAndConn();
    conn->query("BEGIN TRANSACTION");
    database->addExtensionOption("binder_test_conf", common::LogicalTypeID::UINT64,
        common::Value{5}, true /* isConfidential */);
    database->addExtensionOption("binder_test_not_conf", common::LogicalTypeID::UINT64,
        common::Value{2}, false /* isConfidential */);
    binder::Binder binder{conn->getClientContext()};

    binder::ConfidentialStatementAnalyzer analyzerConfidential{};
    auto parsed = parser::Parser::parseQuery("CALL binder_test_conf = 3");
    auto boundStatement = binder.bind(*parsed[0]);
    analyzerConfidential.visit(*boundStatement);
    ASSERT_TRUE(analyzerConfidential.isConfidential());

    binder::ConfidentialStatementAnalyzer analyzerNotConfidential{};
    parsed = parser::Parser::parseQuery("CALL binder_test_not_conf = 444");
    boundStatement = binder.bind(*parsed[0]);
    analyzerConfidential.visit(*boundStatement);
    ASSERT_FALSE(analyzerConfidential.isConfidential());

    parsed = parser::Parser::parseQuery("CALL timeout = 4");
    boundStatement = binder.bind(*parsed[0]);
    analyzerNotConfidential.visit(*boundStatement);
    ASSERT_FALSE(analyzerNotConfidential.isConfidential());
}

// Invalid UTF-8 makes ANTLRInputStream throw antlr4::IllegalArgumentException. The parser must
// convert that to a lbug ParserException at its API boundary, not leak the antlr type (which
// reaches std::terminate in any caller catching only the documented lbug hierarchy). Found by
// the fuzz_cypher_parser libFuzzer harness.
TEST_F(EmptyDBTest, ParseInvalidUtf8ThrowsParserException) {
    const std::string invalidUtf8 = "COM\xff\xff=TT]";
    EXPECT_THROW(parser::Parser::parseQuery(invalidUtf8), common::ParserException);
}

TEST_F(EmptyDBTest, QueryInvalidUtf8ReturnsErrorNotCrash) {
    createDBAndConn();
    auto result = conn->query(std::string("MATCH (n) WHERE n.x = '\xff\xff' RETURN n"));
    ASSERT_FALSE(result->isSuccess());
}

} // namespace testing
} // namespace lbug
