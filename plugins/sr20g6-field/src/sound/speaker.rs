//! Plays the synthesised sound through two of the simulator's audio streams.
use super::Scene;
use sr20g6_core::sound::{Drive, Place, RATE, Voice};
use std::sync::{Arc, Mutex, PoisonError};
use xplane_plugin::audio_stream::{AudioStream, StreamParams};
use xplane_sdk_sys as sdk;

/// Amplification on the cabin and outside buses. Measured in X-Plane 12.4.5
/// against the stock engine at full power, which this matches.
const BUS_GAIN: [f32; 2] = [1.9, 1.9];
/// Frames between attempts to open the streams.
const RETRY: u32 = 120;
/// Attempts before the stock sound is left alone for good.
const ATTEMPTS: u32 = 10;

/// The state the audio thread reads. The main thread writes it once a frame.
type Feed = Arc<Mutex<Drive>>;

struct Outlet {
    stream: AudioStream,
    feed: Feed,
}

impl Outlet {
    fn open(place: Place, drive: Drive) -> Result<Self, String> {
        let feed = Arc::new(Mutex::new(drive));
        let mut voice = Voice::new(place, 0x5320 + place as u64);
        let reader = Arc::clone(&feed);
        let mut latest = drive;
        let stream = AudioStream::open(
            StreamParams {
                bus: match place {
                    Place::Cabin => sdk::xplm_AudioInterior,
                    Place::Outside => sdk::xplm_AudioExteriorAircraft,
                },
                rate: RATE,
                channels: place.channels() as i32,
                spatial: place == Place::Outside,
            },
            move |out| {
                // Never wait for the main thread here. The last state will do.
                if let Ok(drive) = reader.try_lock() {
                    latest = *drive;
                }
                voice.fill(&latest, out);
            },
        )?;
        Ok(Self { stream, feed })
    }

    fn feed(&self, drive: Drive) {
        *self.feed.lock().unwrap_or_else(PoisonError::into_inner) = drive;
    }
}

/// Both streams, while they are open.
#[derive(Default)]
pub(crate) struct Speaker {
    outlets: Option<[Outlet; 2]>,
    wait: u32,
    failures: u32,
}

impl Speaker {
    /// Follow this frame's scene. Returns whether the sound is playing, and a
    /// line for the log when that changed.
    pub fn follow(&mut self, scene: Option<&Scene>) -> (bool, Option<String>) {
        let Some(scene) = scene else {
            self.close();
            return (false, None);
        };
        if let Some([cabin, outside]) = &self.outlets {
            if cabin.stream.playing() && outside.stream.playing() {
                cabin.feed(scene.cabin);
                outside.feed(scene.outside);
                outside.stream.place(scene.place, scene.velocity);
                return (true, None);
            }
            self.close();
            self.wait = RETRY;
            return (false, Some("Engine sound stopped. Reopening.".into()));
        }
        if self.failures >= ATTEMPTS {
            return (false, None);
        }
        if self.wait > 0 {
            self.wait -= 1;
            return (false, None);
        }
        let opened = Outlet::open(Place::Cabin, scene.cabin)
            .and_then(|cabin| Ok([cabin, Outlet::open(Place::Outside, scene.outside)?]));
        match opened {
            Ok(outlets) => {
                for (outlet, gain) in outlets.iter().zip(BUS_GAIN) {
                    outlet.stream.volume(gain);
                }
                outlets[1].stream.fade(20.0, 8000.0);
                outlets[1].stream.place(scene.place, scene.velocity);
                self.outlets = Some(outlets);
                self.failures = 0;
                (true, Some("Engine sound synthesis playing.".into()))
            }
            Err(reason) => {
                self.wait = RETRY;
                self.failures += 1;
                let line = (self.failures == ATTEMPTS)
                    .then(|| format!("Engine sound unavailable ({reason}). Using the stock one."));
                (false, line)
            }
        }
    }

    /// Stop both streams. Call before the simulator takes its audio away.
    pub fn close(&mut self) {
        self.outlets = None;
        self.wait = 0;
    }

    /// The simulator rebuilt its audio: try again from the beginning.
    pub fn renew(&mut self) {
        self.close();
        self.failures = 0;
    }
}
