#include "page.hpp"
#include <chrono>
#include <iostream>
#include <string>

int main() {
    using namespace goany;
    using clock = std::chrono::steady_clock;
    std::string mode;
    std::uint32_t seed, rows;
    if (!(std::cin >> mode >> seed >> rows)) return 1;
    const bool ids = mode != "ptr", ptrs = mode != "id";
    std::uint64_t sum = 0;
    auto start = clock::now();
    for (std::uint32_t i = 0; i < rows; ++i) {
        auto x = i * 2654435761u + seed;
        if (ids) {
            auto y = ValueLogFileID(x);
            sum += std::uint64_t(y) + ValueLogSegmentID(y) + IsValueLogFileID(x);
        }
        if (ptrs) {
            auto encoded = ValuePtrMarkGrouped((x >> 3) & 0x7fffffu, std::uint8_t(x >> 24));
            ValuePtr v{};
            v.Length = (i & 1) ? encoded : x;
            sum += std::uint64_t(encoded) + ValuePtrRecordLength(v) + ValuePtrSubIndex(v);
        }
    }
    auto elapsed = std::chrono::duration_cast<std::chrono::nanoseconds>(clock::now() - start);
    std::cout << sum << ' ' << elapsed.count() << '\n';
}
