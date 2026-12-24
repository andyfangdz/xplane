//! Render the engine sound to WAV files, without the simulator.
//!
//! `sound hold FILE cabin|outside RPM MAP SECONDS [key=value ...]` holds one
//! state. Keys: gain, distance, aspect, door, rough, mag (1 for one magneto).
//! `sound flight FOLDER` writes the listening set: start, idle, run-up,
//! take-off, cruise, landing and shutdown, inside and outside.
//! `sound speed` times the synthesis.
use sr20g6_core::sound::{Drive, Place, RATE, Voice};
use std::{fs, io, path::Path, time::Instant};

/// Sixty updates a second, as the simulator would give.
const FRAME: usize = RATE as usize / 60;

fn wav(path: &Path, samples: &[f32], channels: usize) -> io::Result<()> {
    let data = 2 * samples.len() as u32;
    let align = 2 * channels as u16;
    let mut out = Vec::with_capacity(44 + data as usize);
    out.extend_from_slice(b"RIFF");
    out.extend_from_slice(&(36 + data).to_le_bytes());
    out.extend_from_slice(b"WAVEfmt \x10\0\0\0\x01\0");
    out.extend_from_slice(&(channels as u16).to_le_bytes());
    out.extend_from_slice(&(RATE as u32).to_le_bytes());
    out.extend_from_slice(&(RATE as u32 * u32::from(align)).to_le_bytes());
    out.extend_from_slice(&align.to_le_bytes());
    out.extend_from_slice(b"\x10\0data");
    out.extend_from_slice(&data.to_le_bytes());
    for sample in samples {
        out.extend_from_slice(&((sample.clamp(-1.0, 1.0) * 32767.0) as i16).to_le_bytes());
    }
    fs::write(path, out)
}

/// Play a state that depends on time.
fn play(place: Place, seconds: f64, drive: impl Fn(f64) -> Drive) -> Vec<f32> {
    let mut voice = Voice::new(place, 11);
    let mut out = Vec::new();
    let mut block = vec![0.0; FRAME * place.channels()];
    for i in 0..(seconds * 60.0) as usize {
        voice.fill(&drive(i as f64 / 60.0), &mut block);
        out.extend_from_slice(&block);
    }
    out
}

/// Straight lines between points in time.
fn line(points: &[(f64, f64)], t: f64) -> f64 {
    let after = points.iter().position(|p| p.0 > t);
    match after {
        Some(0) => points[0].1,
        None => points[points.len() - 1].1,
        Some(i) => {
            let (a, b) = (points[i - 1], points[i]);
            a.1 + (b.1 - a.1) * (t - a.0) / (b.0 - a.0)
        }
    }
}

/// One scene: length, then shaft speed, manifold pressure and the rest.
fn scene(name: &str, t: f64) -> Drive {
    let mut d = Drive {
        burning: true,
        ..Drive::default()
    };
    match name {
        "start" => {
            // Shaft speed as the simulator turns it.
            let rpm = [
                (0.4, 0.0),
                (0.6, 60.0),
                (0.9, 150.0),
                (2.0, 175.0),
                (2.2, 235.0),
                (2.4, 379.0),
                (2.6, 500.0),
                (2.8, 600.0),
                (3.2, 760.0),
                (3.6, 890.0),
                (4.3, 1060.0),
                (5.0, 1120.0),
                (8.0, 1000.0),
            ];
            d.rpm = line(&rpm, t);
            d.map_inhg = line(&[(2.2, 29.5), (3.2, 15.0), (5.0, 12.5), (8.0, 11.5)], t);
            d.cranking = (0.4..2.6).contains(&t);
            d.burning = t > 2.2;
        }
        "idle" => (d.rpm, d.map_inhg) = (950.0, 11.0),
        "runup" => {
            let rpm = [
                (1.0, 1000.0),
                (4.0, 1700.0),
                (8.0, 1700.0),
                (8.8, 1625.0),
                (12.0, 1625.0),
                (12.8, 1700.0),
                (15.0, 1700.0),
                (15.8, 1610.0),
                (19.0, 1610.0),
                (19.8, 1700.0),
                (22.0, 1700.0),
                (23.2, 1380.0),
                (24.8, 1700.0),
                (26.0, 1380.0),
                (27.6, 1700.0),
                (29.0, 1700.0),
                (31.0, 1000.0),
            ];
            d.rpm = line(&rpm, t);
            let map = [
                (1.0, 11.5),
                (3.5, 16.5),
                (22.0, 16.5),
                (23.2, 18.0),
                (24.8, 16.5),
                (26.0, 18.0),
                (27.6, 16.5),
                (29.0, 16.5),
                (30.0, 10.5),
            ];
            d.map_inhg = line(&map, t);
            d.single_mag = (8.0..12.0).contains(&t) || (15.0..19.0).contains(&t);
        }
        "takeoff" => {
            d.rpm = line(
                &[(1.0, 1000.0), (4.0, 2450.0), (9.0, 2660.0), (13.0, 2700.0)],
                t,
            );
            d.map_inhg = line(&[(1.0, 11.5), (3.5, 28.5)], t);
        }
        "cruise" => {
            d.rpm = line(&[(12.0, 2500.0), (14.0, 2250.0)], t);
            d.map_inhg = line(&[(12.0, 23.5), (13.5, 15.0)], t);
        }
        "landing" => {
            let rpm = [
                (4.0, 2350.0),
                (6.0, 1900.0),
                (10.0, 1750.0),
                (12.0, 1250.0),
                (16.0, 800.0),
            ];
            d.rpm = line(&rpm, t);
            d.map_inhg = line(&[(4.0, 17.0), (5.5, 13.0), (10.0, 12.0), (11.0, 9.5)], t);
        }
        _ => {
            let rpm = [
                (2.0, 1000.0),
                (2.35, 750.0),
                (2.75, 583.0),
                (3.15, 453.0),
                (3.75, 281.0),
                (4.15, 168.0),
                (4.55, 99.0),
                (4.95, 24.0),
                (5.2, 0.0),
            ];
            d.rpm = line(&rpm, t);
            d.map_inhg = line(&[(2.0, 11.5), (5.0, 29.0)], t);
            d.burning = t < 2.1;
        }
    }
    d
}

const SCENES: [(&str, f64); 7] = [
    ("start", 12.0),
    ("idle", 10.0),
    ("runup", 33.0),
    ("takeoff", 20.0),
    ("cruise", 20.0),
    ("landing", 22.0),
    ("shutdown", 7.0),
];

fn place(name: &str) -> Place {
    if name == "cabin" {
        Place::Cabin
    } else {
        Place::Outside
    }
}

fn main() -> io::Result<()> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let words: Vec<&str> = args.iter().map(String::as_str).collect();
    match words.as_slice() {
        ["hold", file, view, rpm, map, seconds, rest @ ..] => {
            let number = |text: &str| text.parse::<f64>().map_err(io::Error::other);
            let mut d = Drive {
                rpm: number(rpm)?,
                map_inhg: number(map)?,
                burning: true,
                ..Drive::default()
            };
            for item in rest {
                let (key, value) = item.split_once('=').unwrap_or((item, "1"));
                let value = number(value)?;
                match key {
                    "gain" => d.gain = value,
                    "distance" => d.distance_m = value,
                    "aspect" => d.aspect = value,
                    "door" => d.door = value,
                    "rough" => d.roughness = value,
                    "mag" => d.single_mag = value == 1.0,
                    _ => return Err(io::Error::other(format!("unknown key {key}"))),
                }
            }
            let view = place(view);
            let sound = play(view, number(seconds)?, |_| d);
            wav(Path::new(file), &sound, view.channels())
        }
        ["flight", folder] => {
            fs::create_dir_all(folder)?;
            for (name, seconds) in SCENES {
                for (view, label) in [(Place::Cabin, "inside"), (Place::Outside, "outside")] {
                    let sound = play(view, seconds, |t| scene(name, t));
                    let path = Path::new(folder).join(format!("{name}-{label}.wav"));
                    wav(&path, &sound, view.channels())?;
                }
            }
            Ok(())
        }
        ["speed"] => {
            for view in [Place::Cabin, Place::Outside] {
                let begin = Instant::now();
                let sound = play(view, 60.0, |_| scene("takeoff", 15.0));
                let cost = begin.elapsed().as_secs_f64() / 60.0;
                println!(
                    "{view:?}: {:.2} % of one core, peak {:.2}",
                    100.0 * cost,
                    sound.iter().fold(0.0_f32, |m, v| m.max(v.abs()))
                );
            }
            Ok(())
        }
        _ => Err(io::Error::other("see the notes at the top of sound.rs")),
    }
}
