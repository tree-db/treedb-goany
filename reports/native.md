# Native qualification results

Linux amd64, Go 1.26.3, GCC 15.2, rustc 1.98.1 and Node 22.22.1.
Run [the qualification script](../QUALIFICATION.md) to repeat this check.

The independent C++ and Rust clients returned all 1,280 reference rows with
zero differences. Each generated library was identical across two generations.
The remaining comparisons exercise ordinary program generation.

The numbers include a fresh process, formatting and pipes for each client.
They describe this run only. There is no comparable prior library, and we
did not measure native allocator activity. No database speedup is implied.

```text
treedb b2d155005926a0b7b86ed82b3ad0f44ee91e1318
goany f09dbd33afabc1b5a632ad7a6a4b8863a76e9f55
oracle PASS 1280 vectors, 527534 vectors/s including process and I/O, sha256 b272acbf8bb4657e365ba1330db8ca92c759ceaa974719e0a6ec33506553bb7d
cpp PASS 1280 vectors, 1164196 vectors/s including process and I/O, sha256 b272acbf8bb4657e365ba1330db8ca92c759ceaa974719e0a6ec33506553bb7d
rust PASS 1280 vectors, 2380218 vectors/s including process and I/O, sha256 b272acbf8bb4657e365ba1330db8ca92c759ceaa974719e0a6ec33506553bb7d
escape-cpp PASS 256 vectors, 232025 vectors/s including process and I/O, sha256 66061b1c402ef79b983841eafb025d9e9f0da4958d7098538a4244e9b41e44d6
escape-js PASS 256 vectors, 4917 vectors/s including process and I/O, sha256 66061b1c402ef79b983841eafb025d9e9f0da4958d7098538a4244e9b41e44d6
dot-cpp PASS 129 vectors, 96761 vectors/s including process and I/O, sha256 75ba6980bfc6c5d1a550604b01b39bd3074bf15ae98a6e2363e745ebf4b3d2dc
precision-js PASS 1 vectors, 21 vectors/s including process and I/O, sha256 9a271f2a916b0b6ee6cecb2426f0b3206ef074578be55d9bc94f6f3fe3ab86aa
```
