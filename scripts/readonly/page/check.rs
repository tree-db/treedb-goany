mod generated;
use generated::*;
use std::io::{self, BufRead, Write};
use std::panic::{catch_unwind, AssertUnwindSafe};

fn trap(f: impl FnOnce()) -> Option<&'static str> {
    let err = catch_unwind(AssertUnwindSafe(f)).err()?;
    match err.downcast_ref::<Trap>() {
        Some(Trap::Bounds) => Some("short"),
        Some(Trap::Panic("page: packed ValuePtr offset overflows u32")) => Some("overflow"),
        _ => std::panic::resume_unwind(err),
    }
}

fn probe(
    n: usize,
    align: usize,
    width: usize,
    write: impl FnOnce(&mut [u8]),
    read: impl Fn(&[u8]) -> bool,
) -> String {
    let mut raw = [0xa5; 64];
    let start = 16 + align;
    let data = &mut raw[start..start + n];
    if n < width {
        assert_eq!(
            trap(|| {
                read(data);
            }),
            Some("short")
        );
    }
    let failure = trap(|| write(data));
    if n < width {
        assert_eq!(failure, Some("short"));
    }
    let result = if let Some(kind) = failure {
        kind.to_owned()
    } else {
        assert!(read(data));
        data[..width]
            .iter()
            .map(|byte| format!("{byte:02x}"))
            .collect()
    };
    assert!(raw[..start].iter().all(|&b| b == 0xa5));
    let end = start + if failure.is_some() { 0 } else { width };
    assert!(raw[end..].iter().all(|&b| b == 0xa5));
    result
}

fn main() {
    let hook = std::panic::take_hook();
    std::panic::set_hook(Box::new(move |info| {
        if !info.payload().is::<Trap>() {
            hook(info);
        }
    }));
    let mut output = io::BufWriter::new(io::stdout().lock());
    for line in io::stdin().lock().lines() {
        let line = line.unwrap();
        let mut fields = line.split_whitespace();
        let mut next = || fields.next().unwrap();
        let offset: u64 = next().parse().unwrap();
        let length: u32 = next().parse().unwrap();
        let file: u32 = next().parse().unwrap();
        let expected: u32 = next().parse().unwrap();
        let index: u16 = next().parse().unwrap();
        let n: usize = next().parse().unwrap();
        let align: usize = next().parse().unwrap();
        assert!(fields.next().is_none());
        let v = ValuePtr {
            Offset: offset,
            Length: length,
            FileID: file,
        };
        let h = PageHeader {
            PageID: offset,
            Checksum: length,
            Flags: file as u16,
            Count: index,
        };
        let log: LeafLogPtr = LogRecordRef {
            FileID: file,
            Offset: offset,
            RecordLengthHint: length,
            SubIndex: index,
        };
        let values = probe(n, align, 16, |b| v.Encode(b), |b| DecodeValuePtr(b) == v);
        let headers = probe(n, align, 16, |b| h.Encode(b), |b| DecodeHeader(b) == h);
        let packed = probe(
            n,
            align,
            12,
            |b| EncodePackedValuePtr(b, v),
            |b| DecodePackedValuePtr(b) == v,
        );
        let logs = probe(
            n,
            align,
            18,
            |b| EncodeLogRecordRef(b, log),
            |b| DecodeLogRecordRef(b) == log,
        );
        let child = LeafLogChildRef(log);
        let other = PageChildRef(offset);
        assert!(child.IsLeafLog() && !child.IsPage() && other.IsPage() && !other.IsLeafLog());
        assert_eq!(
            (child.Log, child.Page, other.Page, other.Log),
            (log, 0, offset, LogRecordRef::default())
        );
        let lv = child.Log.ValuePtr();
        let (valid, leaf) = match LeafLogPtrFromValuePtr(v) {
            Ok(leaf) => {
                assert_eq!(leaf.ValuePtr(), v);
                (true, leaf)
            }
            Err(e) => {
                assert_eq!(
                    e,
                    format!("page: leaf log pointer requires value-log file id, got {file}")
                );
                (false, LeafLogPtr::default())
            }
        };
        writeln!(output,"{values} {headers} {packed} {logs} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {valid} {} {} {} {}",
            ValuePtrRecordLength(v),ValuePtrRecordLengthHintMatches(v,expected),ValuePtrIsCompressed(v),ValuePtrIsGrouped(v),ValuePtrSubIndex(v),
            ValuePtrMarkCompressed(length),ValuePtrMarkGrouped(length,index as u8),
            IsValueLogFileID(file),ValueLogFileID(file),ValueLogSegmentID(file),
            log.ValueLogFileID(),log.RecordLength(),log.IsGrouped(),lv.Offset,lv.Length,lv.FileID,
            leaf.FileID,leaf.Offset,leaf.RecordLengthHint,leaf.SubIndex).unwrap();
    }
    output.flush().unwrap();
}
