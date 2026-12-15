use std::hint::black_box;
use std::io;
use std::time::Instant;

fn main() {
    let mut request = String::new();
    io::stdin().read_line(&mut request).unwrap();
    let mut fields = request.split_whitespace().skip(1);
    let seed = (fields.next().unwrap().parse::<u32>().unwrap() & 65535) as i32;
    let rows = fields.next().unwrap().parse::<i32>().unwrap();
    let warm = black_box(program::workload(seed, rows));
    let start = Instant::now();
    let sum = black_box(program::workload(black_box(seed), rows));
    let elapsed = start.elapsed().as_nanos();
    assert_eq!(sum, warm);
    println!("{sum} {elapsed}");
}
