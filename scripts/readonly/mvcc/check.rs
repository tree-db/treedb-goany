mod codec;
mod overlap;
use codec::*;
use std::io::{self, BufRead, Write};
fn bytes(s: &str) -> Vec<u8> {
    s.as_bytes()
        .chunks_exact(2)
        .map(|p| u8::from_str_radix(std::str::from_utf8(p).unwrap(), 16).unwrap())
        .collect()
}
fn main() {
    #[cfg(generated_codec)]
    codec::check_nil();

    if std::env::args().nth(1).as_deref() == Some("overlap") {
        overlap::check();
        return;
    }
    let mut w = io::BufWriter::new(io::stdout().lock());
    for line in io::stdin().lock().lines() {
        let line = line.unwrap();
        let f: Vec<_> = line.split(' ').collect();
        let ts = f[0].parse::<u64>().unwrap();
        let k = &bytes(f[1]);
        let p = &bytes(f[2]);
        #[cfg(has_ranges)]
        let end = &bytes(f[3]);
        let dst = || {
            let mut d = Vec::with_capacity(if f[4] == "1" { 65562 } else { 2 });
            d.extend_from_slice(&[7, 255]);
            d
        };
        let (n, e) = encoded_len(k);
        write!(w, "{n}/{e} ").unwrap();
        macro_rules! emit {
            ($b:expr,$t:expr,$e:expr) => {{
                for v in ($b).iter() {
                    write!(w, "{v:02x}").unwrap();
                }
                write!(w, "/{}/{} ", $t, $e).unwrap();
            }};
        }
        let (b, e) = encode(k, ts);
        emit!(b, 0, e);
        let mut d = dst();
        let e = append(&mut d, k, ts);
        emit!(d, 0, e);
        let (b, t, e) = decode(p);
        emit!(b, t, e);
        let mut d = dst();
        let (t, e) = decode_append(&mut d, p);
        emit!(d, t, e);
        write!(w, "{} ", in_namespace(p)).unwrap();
        #[cfg(has_ranges)]
        for (b, ok) in [
            version_affinity_prefix(p),
            version_prefix(p),
            exact_version_range(p, end),
        ] {
            if ok {
                assert_eq!(b.as_ptr(), p.as_ptr());
            }
            emit!(b, ok as u8, 0);
        }
        for fun in [append_namespace_lower, append_namespace_upper] {
            let mut d = dst();
            fun(&mut d);
            emit!(d, 0, 0);
        }
        for fun in [
            append_logical_prefix_lower,
            append_logical_prefix_upper,
            append_key_versions_lower,
            append_key_versions_upper,
        ] {
            let mut d = dst();
            let e = fun(&mut d, k);
            emit!(d, 0, e);
        }
        writeln!(w).unwrap();
    }
}
