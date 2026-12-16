{
    const [, raw, count] = require("fs").readFileSync(0, "utf8").trim().split(/\s+/);
    const seed = Number(raw) & 65535;
    const rows = Number(count);
    const warm = workload(seed, rows);
    const start = process.hrtime.bigint();
    const sum = workload(seed, rows);
    const elapsed = process.hrtime.bigint() - start;
    if (sum !== warm) throw new Error("unstable workload");
    console.log(sum, elapsed.toString());
}
