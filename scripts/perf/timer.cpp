#include <chrono>
#include <iostream>
#define main generated_main
#include "program.cpp"
#undef main

int main() {
    using clock = std::chrono::steady_clock;
    std::string name;
    std::uint32_t seed, rows;
    if (!(std::cin >> name >> seed >> rows)) return 1;
    seed &= 65535;
    auto warm = workload(seed, rows);
#ifdef ALLOCATION_PROBE
    extern std::uint64_t allocations, requested;
    allocations = requested = 0;
    auto result = workload(seed, rows);
    const auto calls = allocations, bytes = requested;
    if (result != warm) return 2;
    std::cout << result << ' ' << calls << ' ' << bytes << '\n';
#else
    auto start = clock::now();
    auto sum = workload(seed, rows);
    auto elapsed = std::chrono::duration_cast<std::chrono::nanoseconds>(clock::now() - start);
    if (sum != warm) return 2;
    std::cout << sum << ' ' << elapsed.count() << '\n';
#endif
}
