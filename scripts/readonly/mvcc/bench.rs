mod codec;

use std::env;
use std::fs;
use std::hint::black_box;
#[cfg(not(count_alloc))]
use std::time::Instant;

// Timed executables use the default allocator. Build again with
// --cfg count_alloc for the separately invoked allocation measurements.
#[cfg(count_alloc)]
mod allocation {
    use std::alloc::{GlobalAlloc, Layout, System};
    use std::sync::atomic::{AtomicU64, Ordering::Relaxed};

    struct Counting;
    static CALLS: AtomicU64 = AtomicU64::new(0);
    static BYTES: AtomicU64 = AtomicU64::new(0);

    fn record(size: usize) {
        CALLS.fetch_add(1, Relaxed);
        BYTES.fetch_add(size as u64, Relaxed);
    }

    // Allocation and deallocation forward the caller's layout to System.
    unsafe impl GlobalAlloc for Counting {
        unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
            record(layout.size());
            unsafe { System.alloc(layout) }
        }
        unsafe fn alloc_zeroed(&self, layout: Layout) -> *mut u8 {
            record(layout.size());
            unsafe { System.alloc_zeroed(layout) }
        }
        unsafe fn realloc(&self, ptr: *mut u8, layout: Layout, size: usize) -> *mut u8 {
            record(size);
            unsafe { System.realloc(ptr, layout, size) }
        }
        unsafe fn dealloc(&self, ptr: *mut u8, layout: Layout) {
            unsafe { System.dealloc(ptr, layout) }
        }
    }

    #[global_allocator]
    static ALLOCATOR: Counting = Counting;

    pub fn snapshot() -> (u64, u64) {
        (CALLS.load(Relaxed), BYTES.load(Relaxed))
    }
}

const CORPUS_SIZE: usize = 2048;
const BATCH_SIZE: usize = 32;
const BUFFER_SIZE: usize = 256;
const ARENA_SIZE: usize = 32 * 1024;

#[derive(Clone, Copy)]
enum Mode {
    AppendReuse,
    AppendGrowth,
    DecodeReuse,
    PrefixRange,
    LogicalBounds,
    StageBatch,
}

const WORKLOADS: [(Mode, &str); 6] = [
    (Mode::AppendReuse, "append_reused"),
    (Mode::AppendGrowth, "append_growth"),
    (Mode::DecodeReuse, "decode_reused"),
    (Mode::PrefixRange, "prefix_range"),
    (Mode::LogicalBounds, "logical_bounds"),
    (Mode::StageBatch, "stage_32"),
];

struct Mutation<'a> {
    key: &'a [u8],
    physical: &'a [u8],
    upper: Vec<u8>,
    value: &'a [u8],
    timestamp: u64,
    deleted: bool,
}

#[derive(Clone, Copy, Default)]
struct Entry {
    start: usize,
    key_end: usize,
    value_end: usize,
}

struct Workspace {
    buf: Vec<u8>,
    bound: Vec<u8>,
    growth: Vec<u8>,
    arena: Vec<u8>,
    entries: [Entry; BATCH_SIZE],
}

#[derive(Default)]
struct Output<'a> {
    first: &'a [u8],
    second: &'a [u8],
    third: &'a [u8],
    number: u64,
    entries: &'a [Entry],
}

fn read_bytes<'a>(data: &mut &'a [u8]) -> &'a [u8] {
    let len = u16::from_le_bytes(data[..2].try_into().unwrap()) as usize;
    let (field, rest) = data[2..].split_at(len);
    *data = rest;
    field
}

fn read_corpus(mut data: &[u8]) -> Vec<Mutation<'_>> {
    let mut items = Vec::with_capacity(CORPUS_SIZE);
    for _ in 0..CORPUS_SIZE {
        let key = read_bytes(&mut data);
        let physical = read_bytes(&mut data);
        let value = read_bytes(&mut data);
        let timestamp = u64::from_le_bytes(data[..8].try_into().unwrap());
        let deleted = data[8] != 0;
        data = &data[9..];
        let mut upper = physical[..physical.len() - 8].to_vec();
        *upper.last_mut().unwrap() = 1;
        items.push(Mutation {
            key,
            physical,
            upper,
            value,
            timestamp,
            deleted,
        });
    }
    assert!(data.is_empty(), "unexpected fixture bytes");
    items
}

impl Workspace {
    fn new() -> Self {
        Self {
            buf: Vec::with_capacity(BUFFER_SIZE),
            bound: Vec::with_capacity(BUFFER_SIZE),
            growth: Vec::new(),
            arena: Vec::with_capacity(ARENA_SIZE),
            entries: [Entry::default(); BATCH_SIZE],
        }
    }

    // The same two passes and entry offsets as the Go staging model.
    #[inline(never)]
    fn stage(&mut self, items: &[Mutation<'_>]) -> Output<'_> {
        let max_int = isize::MAX as usize;
        let mut total = 0;
        for m in items {
            let (n, status) = codec::encoded_len(m.key);
            assert_eq!(status, 0);
            let value_bytes = if m.deleted {
                1
            } else {
                assert_ne!(m.value.len(), max_int, "value size overflow");
                1 + m.value.len()
            };
            assert!(n <= max_int - total && value_bytes <= max_int - total - n);
            total += n + value_bytes;
        }

        assert!(total <= self.arena.capacity(), "arena is too small");
        self.arena.clear();
        for (i, m) in items.iter().enumerate() {
            let start = self.arena.len();
            assert_eq!(codec::append(&mut self.arena, m.key, m.timestamp), 0);
            let key_end = self.arena.len();
            if m.deleted {
                self.arena.push(2);
            } else {
                self.arena.push(1);
                self.arena.extend_from_slice(m.value);
            }
            self.entries[i] = Entry {
                start,
                key_end,
                value_end: self.arena.len(),
            };
        }
        assert_eq!(self.arena.len(), total, "staged size mismatch");
        Output {
            first: &self.arena,
            number: total as u64,
            entries: &self.entries[..items.len()],
            ..Output::default()
        }
    }

    fn run<'a>(&'a mut self, items: &'a [Mutation<'_>], mode: Mode, i: usize) -> Output<'a> {
        if matches!(mode, Mode::StageBatch) {
            let start = (i % (CORPUS_SIZE / BATCH_SIZE)) * BATCH_SIZE;
            return self.stage(&items[start..start + BATCH_SIZE]);
        }
        let m = &items[i % CORPUS_SIZE];
        match mode {
            Mode::AppendReuse => {
                self.buf.clear();
                assert_eq!(codec::append(&mut self.buf, m.key, m.timestamp), 0);
                Output {
                    first: &self.buf,
                    ..Output::default()
                }
            }
            Mode::AppendGrowth => {
                self.growth = Vec::new();
                assert_eq!(codec::append(&mut self.growth, m.key, m.timestamp), 0);
                Output {
                    first: &self.growth,
                    ..Output::default()
                }
            }
            Mode::DecodeReuse => {
                self.buf.clear();
                let (ts, status) = codec::decode_append(&mut self.buf, m.physical);
                assert_eq!(status, 0);
                Output {
                    first: &self.buf,
                    number: ts,
                    ..Output::default()
                }
            }
            Mode::PrefixRange => {
                let (version, version_ok) = codec::version_prefix(m.physical);
                let lower = &m.physical[..m.physical.len() - 8];
                let (affinity, affinity_ok) = codec::version_affinity_prefix(lower);
                let start = if i % 2 == 0 { lower } else { m.physical };
                let (exact, exact_ok) = codec::exact_version_range(start, &m.upper);
                assert!(
                    version_ok && affinity_ok && exact_ok,
                    "unexpected prefix or range"
                );
                Output {
                    first: version,
                    second: affinity,
                    third: exact,
                    ..Output::default()
                }
            }
            Mode::LogicalBounds => {
                self.buf.clear();
                self.bound.clear();
                let prefix = &m.key[..m.key.len() / 2];
                assert_eq!(codec::append_logical_prefix_lower(&mut self.buf, prefix), 0);
                assert_eq!(
                    codec::append_logical_prefix_upper(&mut self.bound, prefix),
                    0
                );
                Output {
                    first: &self.buf,
                    second: &self.bound,
                    ..Output::default()
                }
            }
            Mode::StageBatch => unreachable!(),
        }
    }
}

#[inline(never)]
fn consume(r: Output<'_>, index: usize) -> u64 {
    let mut v = r.number;
    for data in [r.first, r.second, r.third] {
        if !data.is_empty() {
            v = v.wrapping_add(data.len() as u64 + data[index % data.len()] as u64);
        }
    }
    if !r.entries.is_empty() {
        let e = r.entries[index % r.entries.len()];
        v = v.wrapping_add((e.start + e.key_end + e.value_end) as u64);
    }
    v
}

struct Digest(u64);

impl Digest {
    fn bytes(&mut self, data: &[u8]) {
        for &b in data {
            self.0 = (self.0 ^ b as u64).wrapping_mul(1099511628211);
        }
    }
    fn number(&mut self, value: u64) {
        self.bytes(&value.to_le_bytes());
    }
}

fn verify(w: &mut Workspace, items: &[Mutation<'_>], mode: Mode) -> (u64, u64) {
    let mut d = Digest(14695981039346656037);
    let mut output_bytes = 0;
    for i in 0..corpus_ops(mode) {
        let r = w.run(items, mode, i);
        d.number(r.number);
        for data in [r.first, r.second, r.third] {
            d.number(data.len() as u64);
            d.bytes(data);
            output_bytes += data.len() as u64;
        }
        d.number(r.entries.len() as u64);
        for e in r.entries {
            d.number(e.start as u64);
            d.number(e.key_end as u64);
            d.number(e.value_end as u64);
        }
    }
    (d.0, output_bytes)
}

fn corpus_ops(mode: Mode) -> usize {
    if matches!(mode, Mode::StageBatch) {
        CORPUS_SIZE / BATCH_SIZE
    } else {
        CORPUS_SIZE
    }
}

fn run_loop(w: &mut Workspace, items: &[Mutation<'_>], mode: Mode, count: usize) -> u64 {
    let mut sink = 0_u64;
    for i in 0..count {
        sink = sink.wrapping_add(consume(w.run(items, mode, i), i));
    }
    sink
}

#[cfg(not(count_alloc))]
fn latency(w: &mut Workspace, items: &[Mutation<'_>], mode: Mode, count: usize) -> (u128, u64) {
    let mut samples = vec![0; count];
    let mut sink = 0_u64;
    for (i, sample) in samples.iter_mut().enumerate() {
        let start = Instant::now();
        let r = w.run(items, mode, i);
        *sample = start.elapsed().as_nanos();
        sink = sink.wrapping_add(consume(r, i));
    }
    samples.sort_unstable();
    (samples[(99 * count).div_ceil(100) - 1], sink)
}

#[cfg(not(count_alloc))]
fn report(items: &[Mutation<'_>], mode: Mode, name: &str, scale: usize) {
    let mut w = Workspace::new();
    let is_stage = matches!(mode, Mode::StageBatch);
    let count = if is_stage { 16384 } else { 262144 } * scale;
    black_box(run_loop(&mut w, items, mode, (count / 8).min(32768)));
    let start = Instant::now();
    let sink = run_loop(&mut w, items, mode, count);
    let elapsed = start.elapsed().as_nanos();
    let p99_count = if is_stage { 8192 * scale } else { 0 };
    let p99 = if is_stage {
        black_box(latency(&mut w, items, mode, p99_count)).0
    } else {
        0
    };
    let (hash, bytes) = verify(&mut w, items, mode);
    println!("{name} {count} {elapsed} {p99} {p99_count} {hash:016x} {bytes} {sink:016x}");
}

#[cfg(count_alloc)]
fn report(items: &[Mutation<'_>], mode: Mode, name: &str, scale: usize) {
    let mut w = Workspace::new();
    let count = 8 * corpus_ops(mode) * scale;
    black_box(run_loop(&mut w, items, mode, corpus_ops(mode)));
    let before = allocation::snapshot();
    let sink = run_loop(&mut w, items, mode, count);
    let after = allocation::snapshot();
    let (calls, allocated) = (after.0 - before.0, after.1 - before.1);
    let (hash, bytes) = verify(&mut w, items, mode);
    println!("{name} {count} {calls} {allocated} {hash:016x} {bytes} {sink:016x}");
}

fn main() {
    let args: Vec<_> = env::args().collect();
    let run = if cfg!(count_alloc) { "alloc" } else { "timing" };
    assert!(
        args.len() == 4 && args[1] == run,
        "usage: bench-rust {run} FIXTURE SCALE"
    );
    let scale: usize = args[3].parse().unwrap();
    assert!(scale > 0);
    let data = fs::read(&args[2]).unwrap();
    let items = read_corpus(&data);
    for (mode, name) in WORKLOADS {
        report(&items, mode, name, scale);
    }
}
