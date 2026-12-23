//! Read RPM, manifold pressure, pressure altitude, outside air temperature,
//! flow and elapsed seconds. A negative step starts a new sequence. Output
//! four equilibrium and four lagged exhaust temperatures in degrees F.
//! See tools/sr20g6/reference_egt.py. This measures the calibration itself,
//! before any simulator-only transition or handling of sensor faults.
use sr20g6_core::eis::exhaust::{Probes, equilibrium, normalized};
use std::io::{self, BufRead, Read, Write};

fn main() -> io::Result<()> {
    let mut input = io::stdin().lock();
    let mut output = io::BufWriter::new(io::stdout().lock());
    let mut probes = Probes::default();
    let mut row = [0_u8; 48];
    while !input.fill_buf()?.is_empty() {
        input.read_exact(&mut row)?;
        let [rpm, map, pa, oat, gph, dt] =
            std::array::from_fn(|i| f64::from_le_bytes(row[i * 8..i * 8 + 8].try_into().unwrap()));
        if !(1500.0..=12000.0).contains(&pa) || !matches!(dt, -1.0 | 1.0) {
            return Err(io::ErrorKind::InvalidInput.into());
        }
        if dt < 0.0 {
            probes = Probes::default();
        }
        let q = normalized(rpm, map, oat, gph).ok_or(io::ErrorKind::InvalidInput)?;
        let steady = equilibrium(map, oat, q);
        let lagged = probes.step(steady, dt.max(0.0));
        for v in steady.into_iter().chain(lagged) {
            output.write_all(&v.to_le_bytes())?;
        }
    }
    output.flush()
}
