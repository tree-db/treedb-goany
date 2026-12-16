#include "page.hpp"
#include <iostream>
int main() {
    using namespace goany;
    std::cout << std::boolalpha;
    for (int i = 0; i < 256; ++i) {
        std::uint32_t x;
        if (!(std::cin >> x)) return 1;
        auto y = ValueLogFileID(x);
        std::cout << y << ' ' << IsValueLogFileID(x) << ' ' << IsValueLogFileID(y)
                  << ' ' << ValueLogSegmentID(y) << '\n';
    }
    for (int i = 0; i < 1024; ++i) {
        std::uint32_t size, sub;
        if (!(std::cin >> size >> sub)) return 1;
        ValuePtr v{};
        v.Length = ValuePtrMarkGrouped(size, sub);
        std::cout << v.Length << ' ' << ValuePtrRecordLength(v)
                  << ' ' << unsigned(ValuePtrSubIndex(v)) << '\n';
    }
}
