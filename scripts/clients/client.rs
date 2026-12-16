use page::*;
use std::io::{self, Read};

fn main() {
    let mut text = String::new();
    io::stdin().read_to_string(&mut text).unwrap();
    let mut values = text.split_whitespace().map(|s| s.parse::<u32>().unwrap());
    for _ in 0..256 {
        let x = values.next().unwrap();
        let y = ValueLogFileID(x);
        println!("{} {} {} {}", y, IsValueLogFileID(x), IsValueLogFileID(y), ValueLogSegmentID(y));
    }
    for _ in 0..1024 {
        let size = values.next().unwrap();
        let sub = values.next().unwrap() as u8;
        let v = ValuePtr { Offset: 0, FileID: 0, Length: ValuePtrMarkGrouped(size, sub) };
        println!("{} {} {}", v.Length, ValuePtrRecordLength(v), ValuePtrSubIndex(v));
    }
}
