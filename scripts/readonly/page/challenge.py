from wire_oracle import (
    VALUE, HEADER, PACKED, LOG, FILE, GROUP, COMPRESSED, encode, flags, grouped,
    value_to_log, log_to_value, vectors,
)
import hashlib
import subprocess
import sys


def cases():
    for i, (off, length, file) in enumerate(vectors()):
        yield off, length, file, i, (65535 - i) % 65536, 20, i % 8
    for align in range(8):
        for n in range(21):
            for off in (0x11223344, 0x1122334455667788):
                yield off, 0x99aabbcc, 0xddeeff00, 0x1aabbcc, 0x1234, n, align
    for sub in range(65536):
        yield sub, GROUP | 4, FILE | 3, 4, sub, 18, sub % 8


def expected(off, length, file, want, sub, n, align):
    value = (off, length, file)
    header = (off, length, file % 65536, sub)
    log = (file, off, length, sub)
    flag_fields = flags(length, want)
    valid = bool(file & FILE)
    return (
        encode(VALUE, value, n), encode(HEADER, header, n),
        encode(PACKED, value, n), encode(LOG, log, n),
        *flag_fields, length | COMPRESSED, grouped(length, sub),
        valid, file | FILE, file % FILE, file | FILE, flag_fields[0], flag_fields[3],
        *log_to_value(log), valid, *(value_to_log(value) if valid else (0, 0, 0, 0)),
    )


def line(fields):
    return ' '.join(map(str, fields)).lower()


def check(client):
    inputs = list(cases())
    data = ''.join(line(row) + '\n' for row in inputs).encode()
    # Matching clients alone cannot detect a reduced or reordered corpus.
    digest = hashlib.sha256(data).hexdigest()
    if digest != "fa03cc93c58a66ab573dd741b1e84eaaeea860d2d94f85f3663576f703bd7238":
        raise ValueError(f"page corpus changed ({len(inputs)} cases, SHA256 {digest})")
    output = subprocess.check_output([client], input=data)
    validate(inputs, output)
    return {"cases": len(inputs), "input_sha256": digest,
            "output_sha256": hashlib.sha256(output).hexdigest()}


def validate(inputs, output):
    for i, (row, actual) in enumerate(zip(inputs, output.decode().splitlines(), strict=True)):
        want = line(expected(*row))
        if actual != want:
            raise ValueError(f'case {i} {row} expected {want} received {actual}')


if __name__ == '__main__':
    print(check(sys.argv[1]))
