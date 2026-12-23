//! Read one simulated lever, MAP, RPM, pressure altitude and OAT per line.
//! Return the model's fuel target and the weight of the feedback correction.
//! The input includes no aircraft identifier or navigation data.
use sr20g6_core::power::{Tune, deck};
use std::io::{self, BufRead, Write};

fn main() -> io::Result<()> {
    let tune = Tune::default();
    let mut out = io::BufWriter::new(io::stdout().lock());
    for line in io::stdin().lock().lines() {
        let line = line?;
        let mut row = [0.; 5];
        let mut values = line.split_whitespace();
        for field in &mut row {
            *field = values
                .next()
                .and_then(|s| s.parse::<f64>().ok())
                .filter(|x| x.is_finite())
                .ok_or(io::ErrorKind::InvalidData)?;
        }
        let [lever, map, rpm, altitude, oat] = row;
        if values.next().is_some() || !(0.0..=1.0).contains(&lever) {
            return Err(io::ErrorKind::InvalidData.into());
        }
        let target = deck(true, lever, map, rpm, altitude, oat, &tune);
        let (gph, weight) = target.metering(true);
        writeln!(out, "{gph} {weight}")?;
    }
    out.flush()
}
