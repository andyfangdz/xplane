//! Replay healthy, stabilized simulator cruise sweeps retained by
//! tools/sr20g6/mixture_response.py. One flight per invocation.
//! Unlike the recorder calibration example, this includes the installed
//! indication limits and native sensor differences. The first sample
//! represents a steady entry. Later rows use the observed time intervals.
use sr20g6_core::eis::exhaust::{Cruise, Display};
use std::io::{self, BufRead, Read, Write};

fn main() -> io::Result<()> {
    let mut input = io::stdin().lock();
    let mut output = io::BufWriter::new(io::stdout().lock());
    let mut display = Display::default();
    let mut first = true;
    let mut bytes = [0_u8; 15 * 8];
    while !input.fill_buf()?.is_empty() {
        input.read_exact(&mut bytes)?;
        let row: [f64; 15] = std::array::from_fn(|i| {
            f64::from_le_bytes(bytes[i * 8..i * 8 + 8].try_into().unwrap())
        });
        let [
            rpm,
            map,
            gph,
            pa_ft,
            oat_c,
            ias,
            fpm,
            flaps_pct,
            oil_f,
            shaft_pct,
            dt,
            one,
            two,
            three,
            four,
        ] = row;
        if !row.iter().all(|v| v.is_finite()) || !(0.0..=0.85).contains(&dt) || (first && dt != 0.0)
        {
            return Err(io::ErrorKind::InvalidInput.into());
        }
        let state = Cruise {
            running: true,
            healthy: true,
            rpm,
            map,
            gph,
            pa_ft,
            oat_c,
            ias,
            fpm,
            flaps_pct,
            oil_f,
            shaft_pct,
        };
        let raw = [one, two, three, four];
        if first {
            for _ in 0..5 {
                display.indicate(&state, raw, 1.0);
            }
            first = false;
        }
        let result = display.indicate(&state, raw, dt);
        output.write_all(&display.weight().to_le_bytes())?;
        for v in result {
            output.write_all(&v.to_le_bytes())?;
        }
    }
    output.flush()
}
