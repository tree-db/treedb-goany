//! TreeDB's external-version key codec.

const NAMESPACE: &[u8; 9] = b"\0TDBMVCC\x01";
const NAMESPACE_UPPER: &[u8; 9] = b"\0TDBMVCC\x02";
const TERMINATOR: &[u8; 2] = b"\0\0";
const TIMESTAMP_SIZE: usize = 8;
const VERSION_SUFFIX_SIZE: usize = TERMINATOR.len() + TIMESTAMP_SIZE;
const MAX_ENCODED_KEY_SIZE: usize = u16::MAX as usize;

const OK: u8 = 0;
const ZERO_TIMESTAMP: u8 = 1;
const TOO_LARGE: u8 = 2;
const WRONG_NAMESPACE: u8 = 3;
const MALFORMED: u8 = 4;

pub fn encoded_len(logical: &[u8]) -> (usize, u8) {
    match escaped_prefix_len(logical, VERSION_SUFFIX_SIZE) {
        Ok(prefix_len) => (prefix_len + VERSION_SUFFIX_SIZE, OK),
        Err(status) => (0, status),
    }
}

pub fn encode(logical: &[u8], timestamp: u64) -> (Vec<u8>, u8) {
    let mut dst = Vec::new();
    let status = append(&mut dst, logical, timestamp);
    (dst, status)
}

pub fn append(dst: &mut Vec<u8>, logical: &[u8], timestamp: u64) -> u8 {
    if timestamp == 0 {
        return ZERO_TIMESTAMP;
    }
    let prefix_len = match escaped_prefix_len(logical, VERSION_SUFFIX_SIZE) {
        Ok(len) => len,
        Err(status) => return status,
    };
    write_prefix(dst, logical, prefix_len, VERSION_SUFFIX_SIZE);
    dst.extend_from_slice(TERMINATOR);
    dst.extend_from_slice(&(!timestamp).to_be_bytes());
    OK
}

pub fn decode(physical: &[u8]) -> (Vec<u8>, u64, u8) {
    let mut dst = Vec::new();
    let (timestamp, status) = decode_append(&mut dst, physical);
    (dst, timestamp, status)
}

pub fn decode_append(dst: &mut Vec<u8>, physical: &[u8]) -> (u64, u8) {
    let (body, escapes, timestamp) = match inspect(physical) {
        Ok(key) => key,
        Err(status) => return (0, status),
    };
    dst.reserve_exact(body.len() - escapes);
    if escapes == 0 {
        dst.extend_from_slice(body);
    } else {
        let mut rest = body;
        while let Some(zero) = rest.iter().position(|&byte| byte == 0) {
            dst.extend_from_slice(&rest[..=zero]);
            rest = &rest[zero + 2..];
        }
        dst.extend_from_slice(rest);
    }
    (timestamp, OK)
}

pub fn in_namespace(physical: &[u8]) -> bool {
    physical.starts_with(NAMESPACE)
}

/// Returns the prefix through the terminator for sharding version ranges.
pub fn version_affinity_prefix(physical: &[u8]) -> (&[u8], bool) {
    if let Some(tail) = physical.strip_prefix(NAMESPACE) {
        if let Some((body_len, _)) = find_terminator(tail) {
            let prefix_len = NAMESPACE.len() + body_len + TERMINATOR.len();
            return (&physical[..prefix_len], true);
        }
    }
    (&[], false)
}

/// Returns the prefix through the terminator of a complete, valid version.
pub fn version_prefix(physical: &[u8]) -> (&[u8], bool) {
    match inspect(physical) {
        Ok(_) => (&physical[..physical.len() - TIMESTAMP_SIZE], true),
        Err(_) => (&[], false),
    }
}

pub fn exact_version_range<'a>(start: &'a [u8], end: &[u8]) -> (&'a [u8], bool) {
    let (prefix, found) = version_affinity_prefix(start);
    if !found || prefix.len() > MAX_ENCODED_KEY_SIZE - TIMESTAMP_SIZE {
        return (&[], false);
    }
    let suffix = &start[prefix.len()..];
    if !suffix.is_empty() && (suffix.len() != TIMESTAMP_SIZE || suffix == &[0xff; TIMESTAMP_SIZE]) {
        return (&[], false);
    }
    match end.split_last() {
        Some((&1, upper)) if upper == &prefix[..prefix.len() - 1] => (prefix, true),
        _ => (&[], false),
    }
}

pub fn append_namespace_lower(dst: &mut Vec<u8>) {
    dst.extend_from_slice(NAMESPACE);
}

pub fn append_namespace_upper(dst: &mut Vec<u8>) {
    dst.extend_from_slice(NAMESPACE_UPPER);
}

pub fn append_logical_prefix_lower(dst: &mut Vec<u8>, logical: &[u8]) -> u8 {
    let prefix_len = match escaped_prefix_len(logical, 0) {
        Ok(len) => len,
        Err(status) => return status,
    };
    write_prefix(dst, logical, prefix_len, 0);
    OK
}

pub fn append_logical_prefix_upper(dst: &mut Vec<u8>, logical: &[u8]) -> u8 {
    let start = dst.len();
    let status = append_logical_prefix_lower(dst, logical);
    if status == OK {
        // Every appended prefix includes the namespace's version byte (0x01).
        let suffix = &mut dst[start..];
        let last = suffix.iter().rposition(|&byte| byte != 0xff).unwrap();
        suffix[last] += 1;
        dst.truncate(start + last + 1);
    }
    status
}

pub fn append_key_versions_lower(dst: &mut Vec<u8>, logical: &[u8]) -> u8 {
    let prefix_len = match escaped_prefix_len(logical, VERSION_SUFFIX_SIZE) {
        Ok(len) => len,
        Err(status) => return status,
    };
    write_prefix(dst, logical, prefix_len, TERMINATOR.len());
    dst.extend_from_slice(TERMINATOR);
    OK
}

pub fn append_key_versions_upper(dst: &mut Vec<u8>, logical: &[u8]) -> u8 {
    let status = append_key_versions_lower(dst, logical);
    if status == OK {
        *dst.last_mut().unwrap() = 1;
    }
    status
}

fn escaped_prefix_len(logical: &[u8], suffix_len: usize) -> Result<usize, u8> {
    let max_prefix = MAX_ENCODED_KEY_SIZE - suffix_len;
    if logical.len() > max_prefix - NAMESPACE.len() {
        return Err(TOO_LARGE);
    }
    let escapes = logical.iter().filter(|&&byte| byte == 0).count();
    let len = NAMESPACE.len() + logical.len() + escapes;
    if len > max_prefix {
        return Err(TOO_LARGE);
    }
    Ok(len)
}

fn write_prefix(dst: &mut Vec<u8>, logical: &[u8], prefix_len: usize, suffix_len: usize) {
    dst.reserve_exact(prefix_len + suffix_len);
    dst.extend_from_slice(NAMESPACE);
    if prefix_len == NAMESPACE.len() + logical.len() {
        dst.extend_from_slice(logical);
        return;
    }
    let mut rest = logical;
    while let Some(zero) = rest.iter().position(|&byte| byte == 0) {
        dst.extend_from_slice(&rest[..=zero]);
        dst.push(0xff);
        rest = &rest[zero + 1..];
    }
    dst.extend_from_slice(rest);
}

fn inspect(physical: &[u8]) -> Result<(&[u8], usize, u64), u8> {
    if physical.len() > MAX_ENCODED_KEY_SIZE {
        return Err(TOO_LARGE);
    }
    let tail = physical.strip_prefix(NAMESPACE).ok_or(WRONG_NAMESPACE)?;
    if tail.len() < VERSION_SUFFIX_SIZE {
        return Err(MALFORMED);
    }
    let (body, suffix) = tail.split_at(tail.len() - VERSION_SUFFIX_SIZE);
    let suffix = suffix.strip_prefix(TERMINATOR).ok_or(MALFORMED)?;
    let escapes = if body.contains(&0) {
        match find_terminator(tail) {
            Some((body_len, escapes)) if body_len == body.len() => escapes,
            _ => return Err(MALFORMED),
        }
    } else {
        0
    };
    let timestamp_bytes = suffix.try_into().map_err(|_| MALFORMED)?;
    let timestamp = !u64::from_be_bytes(timestamp_bytes);
    if timestamp == 0 {
        return Err(ZERO_TIMESTAMP);
    }
    Ok((body, escapes, timestamp))
}

// The first unescaped pair of zeros ends the body, regardless of suffix.
fn find_terminator(mut rest: &[u8]) -> Option<(usize, usize)> {
    let mut body_len = 0;
    let mut escapes = 0;
    loop {
        let zero = rest.iter().position(|&byte| byte == 0)?;
        match *rest.get(zero + 1)? {
            0 => return Some((body_len + zero, escapes)),
            0xff => {
                let consumed = zero + 2;
                rest = &rest[consumed..];
                body_len += consumed;
                escapes += 1;
            }
            _ => return None,
        }
    }
}
