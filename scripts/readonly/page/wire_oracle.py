"""Independent wire-format challenge cases for the next reader checkpoint."""
from itertools import product
from struct import Struct

HEADER = Struct("<QIHH")
VALUE = Struct("<QII")
PACKED = Struct("<III")
LOG = Struct("<IQIH")
FILE = 1 << 31
GROUP = 1 << 30
COMPRESSED = 1 << 31
ORDINAL_BITS = (26, 27, 28, 29, 31, 24, 25, 23)
MAX_HINT = (1 << 23) - 1


def grouped(length, index):
    result = (length & MAX_HINT) | GROUP
    for source, target in enumerate(ORDINAL_BITS):
        result |= ((index >> source) & 1) << target
    return result


def ordinal(length):
    if not length & GROUP:
        return 0
    return sum(((length >> target) & 1) << bit for bit, target in enumerate(ORDINAL_BITS))


def log_to_value(log):
    file_id, offset, length, index = log
    if length & GROUP:
        length = grouped(length, index)
    return offset, length, file_id | FILE


def value_to_log(value):
    offset, length, file_id = value
    if not file_id & FILE:
        raise ValueError("invalid file identifier")
    return file_id ^ FILE, offset, length, ordinal(length)


def vectors():
    offsets = (0, 1, (1 << 32)-1, 1 << 32, (1 << 64)-1)
    files = (0, FILE-1, FILE, FILE+1, 2*FILE-1)
    lengths = (0, 1, MAX_HINT, MAX_HINT+1, (1 << 26)-1, COMPRESSED, 0xffffffff)
    for offset, length, file_id in product(offsets, lengths, files):
        yield offset, length, file_id
    for ordinal_byte, hint in product(range(256), (0, 1, MAX_HINT)):
        yield 0x0102030405060708, grouped(hint, ordinal_byte), FILE+3


def encode(codec, fields, available):
    if available < codec.size:
        return "short"
    if codec is PACKED and fields[0] >= 1 << 32:
        return "overflow"
    return codec.pack(*fields).hex()


def flags(length, expected):
    is_group = bool(length & GROUP)
    hint = length % (1 << (23 if is_group else 26))
    compressed = bool(length & COMPRESSED) and not is_group
    return hint, hint in (0, expected), compressed, is_group, ordinal(length)
