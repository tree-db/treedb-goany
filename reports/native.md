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
goany 824a8e906bec6274c9326cce19e0432ddbebf2f9
oracle PASS 1280 vectors, 128202 vectors/s including process and I/O, sha256 b272acbf8bb4657e365ba1330db8ca92c759ceaa974719e0a6ec33506553bb7d
cpp PASS 1280 vectors, 285767 vectors/s including process and I/O, sha256 b272acbf8bb4657e365ba1330db8ca92c759ceaa974719e0a6ec33506553bb7d
rust PASS 1280 vectors, 388522 vectors/s including process and I/O, sha256 b272acbf8bb4657e365ba1330db8ca92c759ceaa974719e0a6ec33506553bb7d
escape-cpp PASS 256 vectors, 78075 vectors/s including process and I/O, sha256 66061b1c402ef79b983841eafb025d9e9f0da4958d7098538a4244e9b41e44d6
escape-js PASS 256 vectors, 5595 vectors/s including process and I/O, sha256 66061b1c402ef79b983841eafb025d9e9f0da4958d7098538a4244e9b41e44d6
escape-cpp-refs PASS 256 vectors, 88120 vectors/s including process and I/O, sha256 66061b1c402ef79b983841eafb025d9e9f0da4958d7098538a4244e9b41e44d6
dot-cpp PASS 257 vectors, 118241 vectors/s including process and I/O, sha256 a6d408400ee6a82c7f72abe6f59b2d7031ebdf9f8f9664f9d95259da7ce3a294
dot-js PASS 257 vectors, 7380 vectors/s including process and I/O, sha256 a6d408400ee6a82c7f72abe6f59b2d7031ebdf9f8f9664f9d95259da7ce3a294
dot-rust PASS 257 vectors, 191485 vectors/s including process and I/O, sha256 a6d408400ee6a82c7f72abe6f59b2d7031ebdf9f8f9664f9d95259da7ce3a294
dot-cpp-refs PASS 257 vectors, 102451 vectors/s including process and I/O, sha256 a6d408400ee6a82c7f72abe6f59b2d7031ebdf9f8f9664f9d95259da7ce3a294
dot-rust-refs PASS 257 vectors, 229004 vectors/s including process and I/O, sha256 a6d408400ee6a82c7f72abe6f59b2d7031ebdf9f8f9664f9d95259da7ce3a294
precision-js PASS 1 vectors, 45 vectors/s including process and I/O, sha256 9a271f2a916b0b6ee6cecb2426f0b3206ef074578be55d9bc94f6f3fe3ab86aa
```
