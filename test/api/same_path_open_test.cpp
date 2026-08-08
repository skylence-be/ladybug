#include "api_test/api_test.h"
#include "common/exception/io.h"

using namespace lbug::testing;
using namespace lbug::common;
using namespace lbug::main;

class SamePathOpenTest : public ApiTest {
    void SetUp() override { BaseGraphTest::SetUp(); }
};

TEST_F(SamePathOpenTest, testSameProcessSecondWriterRefused) {
    if (databasePath == "" || databasePath == ":memory:") {
        return;
    }
    systemConfig->readOnly = false;
    auto writer = std::make_unique<Database>(databasePath, *systemConfig);
    {
        auto writerConn = std::make_unique<Connection>(writer.get());
        ASSERT_TRUE(writerConn->query("CREATE NODE TABLE Person(name STRING, PRIMARY KEY(name));")
                ->isSuccess());
        ASSERT_TRUE(writerConn->query("CHECKPOINT;")->isSuccess());
    }
    // A second read-write Database on the same path in the same process must be refused up
    // front: POSIX record locks cannot catch this (same-process lock requests do not conflict),
    // and two same-path writers interleave WAL records.
    EXPECT_THROW(std::make_unique<Database>(databasePath, *systemConfig), IOException);
    // Read-only Databases beside the live writer stay allowed (the connection-pool shape).
    auto roConfig = *systemConfig;
    roConfig.readOnly = true;
    std::unique_ptr<Database> reader;
    EXPECT_NO_THROW(reader = std::make_unique<Database>(databasePath, roConfig));
    reader.reset();
    // Releasing the writer frees the path for the next writer.
    writer.reset();
    EXPECT_NO_THROW(std::make_unique<Database>(databasePath, *systemConfig));
}

TEST_F(SamePathOpenTest, testSameProcessInMemoryWritersUnrestricted) {
    // In-memory databases are all independent; the same-path refusal must not apply to them.
    auto config = *systemConfig;
    config.readOnly = false;
    auto first = std::make_unique<Database>(":memory:", config);
    std::unique_ptr<Database> second;
    EXPECT_NO_THROW(second = std::make_unique<Database>(":memory:", config));
}
