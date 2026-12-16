use std::ops::Range;

/// Explicit snapshot semantics when a logical key occupies the destination.
/// This copies the key once and allocates once for a nonempty snapshot.
fn append_snapshot(dst: &mut Vec<u8>, key: Range<usize>, timestamp: u64) -> (u8, usize) {
    let key = dst[key].to_vec();
    dst.clear();
    (super::codec::append(dst, &key, timestamp), key.len())
}

pub fn check() {
    for key in [&b""[..], &[42], &[0], b"A\0B", b"ABCDE"] {
        for capacity in [key.len(), 128] {
            let mut dst = Vec::with_capacity(capacity);
            dst.extend_from_slice(key);
            let (status, copied_bytes) = append_snapshot(&mut dst, 0..key.len(), 13);
            assert_eq!(status, 0);
            assert_eq!(super::codec::encode(key, 13), (dst, 0));
            println!(
                "key={key:?} capacity={capacity} copied_bytes={copied_bytes} snapshot_allocations={}",
                u8::from(copied_bytes != 0)
            );
        }
    }
}
