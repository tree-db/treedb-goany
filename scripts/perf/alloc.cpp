// Link only into the separate allocation probe. This counts ordinary scalar
// operator new requests made by libstdc++ vectors in this single-thread driver.
#include <cstdint>
#include <cstdlib>
#include <new>

std::uint64_t allocations, requested;
void* operator new(std::size_t n) {
    void* p = std::malloc(n ? n : 1);
    if (!p) throw std::bad_alloc();
    ++allocations;
    requested += n;
    return p;
}
void operator delete(void* p) noexcept { std::free(p); }
void operator delete(void* p, std::size_t) noexcept { std::free(p); }
