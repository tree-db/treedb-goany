# Native qualification results

Linux amd64, Go 1.26.3, GCC 11.4.0, rustc 1.92.0 and Node 22.15.0.
Run [the qualification script](../QUALIFICATION.md) to repeat this check.

The independent C++ and Rust clients returned all 1,280 reference rows with
zero differences. Each generated library was identical across two generations.
The remaining comparisons exercise ordinary program generation.

See [paired performance measurements](performance.md) for the steady-state
comparison. The following smoke rates include process startup, formatting
and pipes. The output digests are the correctness evidence.

```text
treedb b2d155005926a0b7b86ed82b3ad0f44ee91e1318
goany 36af2c4ec33fa2e33931f82638a2429fb80999d8
oracle PASS 1280 vectors, 135648 vectors/s including process and I/O, sha256 b272acbf8bb4657e365ba1330db8ca92c759ceaa974719e0a6ec33506553bb7d
cpp PASS 1280 vectors, 335342 vectors/s including process and I/O, sha256 b272acbf8bb4657e365ba1330db8ca92c759ceaa974719e0a6ec33506553bb7d
rust PASS 1280 vectors, 825088 vectors/s including process and I/O, sha256 b272acbf8bb4657e365ba1330db8ca92c759ceaa974719e0a6ec33506553bb7d
escape-cpp PASS 256 vectors, 114918 vectors/s including process and I/O, sha256 66061b1c402ef79b983841eafb025d9e9f0da4958d7098538a4244e9b41e44d6
escape-js PASS 256 vectors, 6024 vectors/s including process and I/O, sha256 66061b1c402ef79b983841eafb025d9e9f0da4958d7098538a4244e9b41e44d6
escape-cpp-refs PASS 256 vectors, 143440 vectors/s including process and I/O, sha256 66061b1c402ef79b983841eafb025d9e9f0da4958d7098538a4244e9b41e44d6
dot-cpp PASS 257 vectors, 169914 vectors/s including process and I/O, sha256 a6d408400ee6a82c7f72abe6f59b2d7031ebdf9f8f9664f9d95259da7ce3a294
dot-js PASS 257 vectors, 8332 vectors/s including process and I/O, sha256 a6d408400ee6a82c7f72abe6f59b2d7031ebdf9f8f9664f9d95259da7ce3a294
dot-rust PASS 257 vectors, 227670 vectors/s including process and I/O, sha256 a6d408400ee6a82c7f72abe6f59b2d7031ebdf9f8f9664f9d95259da7ce3a294
dot-cpp-refs PASS 257 vectors, 123606 vectors/s including process and I/O, sha256 a6d408400ee6a82c7f72abe6f59b2d7031ebdf9f8f9664f9d95259da7ce3a294
dot-rust-refs PASS 257 vectors, 234879 vectors/s including process and I/O, sha256 a6d408400ee6a82c7f72abe6f59b2d7031ebdf9f8f9664f9d95259da7ce3a294
precision-js PASS 1 vectors, 52 vectors/s including process and I/O, sha256 9a271f2a916b0b6ee6cecb2426f0b3206ef074578be55d9bc94f6f3fe3ab86aa
```
