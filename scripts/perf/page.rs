use page::*;
use std::io::{self, Read};
use std::time::Instant;

fn main() {
    let mut text = String::new();
    io::stdin().read_to_string(&mut text).unwrap();
    let mut args = text.split_whitespace();
    let mode = args.next().unwrap();
    let seed: u32 = args.next().unwrap().parse().unwrap();
    let rows: u32 = args.next().unwrap().parse().unwrap();
    let (ids, ptrs) = (mode != "ptr", mode != "id");
    let mut sum = 0u64;
    let start = Instant::now();
    for i in 0..rows {
        let x = i.wrapping_mul(2654435761).wrapping_add(seed);
        if ids {
            let y = ValueLogFileID(x);
            sum += u64::from(y) + u64::from(ValueLogSegmentID(y)) + u64::from(IsValueLogFileID(x));
        }
        if ptrs {
            let encoded = ValuePtrMarkGrouped((x >> 3) & 0x7fffff, (x >> 24) as u8);
            let v = ValuePtr {
                FileID: 0,
                Offset: 0,
                Length: if i & 1 != 0 { encoded } else { x },
            };
            sum += u64::from(encoded) + u64::from(ValuePtrRecordLength(v)) + u64::from(ValuePtrSubIndex(v));
        }
    }
    let elapsed = start.elapsed();
    println!("{} {}", sum, elapsed.as_nanos());
}
