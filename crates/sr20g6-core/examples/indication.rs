//! Binary stdin replay for tools/sr20g6/reference_power.py. No aircraft
//! identifiers, time of day or location. A negative dt starts a new run.
use sr20g6_core::eis::indication::{Indicator, estimate};
use std::io::{self, BufRead, Read, Write};

fn main() -> io::Result<()> {
    let mut input = io::stdin().lock();
    let mut output = io::BufWriter::new(io::stdout().lock());
    let mut display = Indicator::default();
    let mut row = [0_u8; 48];
    while !input.fill_buf()?.is_empty() {
        input.read_exact(&mut row)?;
        let [rpm, map, pa, oat, gph, dt] =
            std::array::from_fn(|i| f64::from_le_bytes(row[i * 8..i * 8 + 8].try_into().unwrap()));
        if dt < 0. {
            display = Indicator::default();
        }
        let pct = estimate(rpm, map, pa, oat, gph);
        display.sample(pct, dt.max(0.));
        for v in [pct, display.value()] {
            output.write_all(&v.unwrap_or(f64::NAN).to_le_bytes())?;
        }
    }
    output.flush()
}
