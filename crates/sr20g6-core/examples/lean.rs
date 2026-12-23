//! Replay one-hertz mixture, flow and EGT samples through the aircraft's
//! lean assist. The first column is 1 to arm, 0 for the following samples.
//! Output uses cylinder numbers 1..4, or 0 when order is unresolved.
use sr20g6_core::eis::Assist;
use std::io::{self, BufRead, Write};

fn main() -> io::Result<()> {
    let audit = std::env::args().nth(1).as_deref() == Some("--peaks");
    let mut assist = Assist::default();
    let mut out = io::BufWriter::new(io::stdout().lock());
    for line in io::stdin().lock().lines() {
        let line = line?;
        let mut values = line.split_whitespace();
        let mut row = [0.0; 7];
        for field in &mut row {
            *field = values
                .next()
                .and_then(|v| v.parse::<f64>().ok())
                .filter(|v| v.is_finite())
                .ok_or(io::ErrorKind::InvalidData)?;
        }
        let [reset, mix, gph, a, b, c, d] = row;
        if values.next().is_some() || !(0.0..=1.0).contains(&mix) || gph <= 0.0 {
            return Err(io::ErrorKind::InvalidData.into());
        }
        let egt = [a, b, c, d];
        if reset == 1.0 {
            assist.arm(&egt, mix, gph);
        } else if reset == 0.0 && assist.on {
            assist.sample(&egt, mix, gph, 1.0);
        } else {
            return Err(io::ErrorKind::InvalidData.into());
        }
        write!(
            out,
            "{} {} {}",
            assist.count,
            assist.first + 1,
            assist.last + 1
        )?;
        for t in assist.peak_at {
            write!(out, " {t}")?;
        }
        // Keep the legacy seven fields for existing replay consumers.
        // The optional four values are the stored peaks in 0.01 F.
        if audit {
            for f in assist.high {
                write!(out, " {:.0}", f * 100.)?;
            }
        }
        writeln!(out)?;
    }
    out.flush()
}
