// Normalize the Goany ABI to the shared driver interface. Borrowed prefixes
// retain their input lifetime and owned destinations move without copying.
#[path = "generated.rs"]
mod generated;
use generated::GoError;

fn status(error: Option<GoError>) -> u8 {
    match error {
        None => 0,
        Some(GoError::ErrZeroTimestamp) => 1,
        Some(GoError::ErrKeyTooLarge) => 2,
        Some(GoError::ErrWrongNamespace) => 3,
        Some(GoError::ErrMalformedKey) => 4,
    }
}

pub fn encoded_len(key: &[u8]) -> (usize, u8) {
    let (length, error) = generated::EncodedLen(Some(key));
    (usize::try_from(length).unwrap(), status(error))
}

pub fn encode(key: &[u8], timestamp: u64) -> (Vec<u8>, u8) {
    let (output, error) = generated::Encode(Some(key), timestamp);
    assert_eq!(output.is_none(), error.is_some());
    (output.unwrap_or_default(), status(error))
}

pub fn append(dst: &mut Vec<u8>, key: &[u8], timestamp: u64) -> u8 {
    let (output, error) = generated::Append(Some(std::mem::take(dst)), Some(key), timestamp);
    *dst = output.expect("Append must preserve the non-nil destination");
    status(error)
}

pub fn decode(key: &[u8]) -> (Vec<u8>, u64, u8) {
    let (output, timestamp, error) = generated::Decode(Some(key));
    let output = output.unwrap_or_default();
    (output, timestamp, status(error))
}

pub fn decode_append(dst: &mut Vec<u8>, key: &[u8]) -> (u64, u8) {
    let (output, timestamp, error) = generated::DecodeAppend(Some(std::mem::take(dst)), Some(key));
    *dst = output.expect("DecodeAppend must preserve the non-nil destination");
    (timestamp, status(error))
}

pub fn in_namespace(key: &[u8]) -> bool {
    generated::InNamespace(Some(key))
}

#[cfg(has_ranges)]
fn borrowed((prefix, ok): (Option<&[u8]>, bool)) -> (&[u8], bool) {
    assert_eq!(prefix.is_some(), ok);
    (prefix.unwrap_or_default(), ok)
}

#[cfg(has_ranges)]
pub fn version_affinity_prefix(key: &[u8]) -> (&[u8], bool) {
    borrowed(generated::VersionAffinityPrefix(Some(key)))
}

#[cfg(has_ranges)]
pub fn version_prefix(key: &[u8]) -> (&[u8], bool) {
    borrowed(generated::VersionPrefix(Some(key)))
}

#[cfg(has_ranges)]
pub fn exact_version_range<'a>(start: &'a [u8], end: &[u8]) -> (&'a [u8], bool) {
    borrowed(generated::ExactVersionRange(Some(start), Some(end)))
}

macro_rules! namespace {
    ($name:ident, $export:ident) => {
        pub fn $name(dst: &mut Vec<u8>) {
            *dst = generated::$export(Some(std::mem::take(dst))).expect("namespace output");
        }
    };
}

namespace!(append_namespace_lower, AppendNamespaceLower);
namespace!(append_namespace_upper, AppendNamespaceUpper);

macro_rules! bound {
    ($name:ident, $export:ident) => {
        pub fn $name(dst: &mut Vec<u8>, key: &[u8]) -> u8 {
            let (output, error) = generated::$export(Some(std::mem::take(dst)), Some(key));
            *dst = output.expect("bound must preserve the non-nil destination");
            status(error)
        }
    };
}

bound!(append_logical_prefix_lower, AppendLogicalPrefixLower);
bound!(append_logical_prefix_upper, AppendLogicalPrefixUpper);
bound!(append_key_versions_lower, AppendKeyVersionsLower);
bound!(append_key_versions_upper, AppendKeyVersionsUpper);

#[cfg(parity_client)]
pub fn check_nil() {
    let (length, error) = generated::EncodedLen(None);
    assert_eq!((length, status(error)), (19, 0));
    let (encoded, error) = generated::Encode(None, 13);
    assert_eq!(status(error), 0);
    let (decoded, timestamp, error) = generated::Decode(encoded.as_deref());
    assert!(decoded.is_none());
    assert_eq!((timestamp, status(error)), (13, 0));

    let (output, error) = generated::Append(None, None, 0);
    assert!(output.is_none());
    assert_eq!(status(error), 1);
    let (output, timestamp, error) = generated::DecodeAppend(Some(Vec::new()), None);
    assert!(output.is_some_and(|bytes| bytes.is_empty()));
    assert_eq!((timestamp, status(error)), (0, 3));
}
