//! Observe PCM submissions without retaining a caller's buffer. Completion
//! runs on the simulation thread, after releasing the state lock.
use crate::state::*;
use xplane_sdk_sys::*;

pub struct Sound {
    until: f64,
    callback: XPLMPCMComplete_f,
    refcon: usize,
}

impl Sound {
    fn complete(self, status: FMOD_RESULT) {
        if let Some(f) = self.callback {
            // SAFETY: SDK clients keep their callback and refcon live until
            // completion. The native guard traps faults at the ABI boundary.
            fault(unsafe { xphost_native::guard::xp_pcm(f, self.refcon as *mut _, status) });
        }
    }
}

pub fn advance(now: f64) {
    let due: Vec<_> = state()
        .sounds
        .iter()
        .filter_map(|(&id, s)| (s.until <= now).then_some(id))
        .collect();
    for id in due {
        finish(id);
    }
}

fn finish(id: usize) -> bool {
    let sound = state().sounds.remove(&id);
    if let Some(sound) = sound {
        sound.complete(FMOD_OK);
        return true;
    }
    false
}

#[unsafe(no_mangle)]
pub extern "C" fn XPLMPlayPCMOnBus(
    audioBuffer: *mut ::std::os::raw::c_void,
    bufferSize: i32,
    soundFormat: FMOD_SOUND_FORMAT,
    freqHz: ::std::os::raw::c_int,
    numChannels: ::std::os::raw::c_int,
    loop_: ::std::os::raw::c_int,
    audioType: XPLMAudioBus,
    inCallback: XPLMPCMComplete_f,
    inRefcon: *mut ::std::os::raw::c_void,
) -> *mut FMOD_CHANNEL {
    let mut sound = Sound {
        until: f64::INFINITY,
        callback: inCallback,
        refcon: inRefcon as usize,
    };
    let bytes = match soundFormat {
        1 => 1,
        2 => 2,
        3 => 3,
        4 | 5 => 4,
        _ => 0,
    };
    if audioBuffer.is_null() || bufferSize <= 0 || freqHz <= 0 || numChannels <= 0 || bytes == 0 {
        sound.complete(1);
        return std::ptr::null_mut();
    }
    let mut s = state();
    if loop_ == 0 {
        sound.until = s.now
            + f64::from(bufferSize)
                / (f64::from(freqHz) * f64::from(numChannels) * f64::from(bytes));
    }
    let id = s.handle();
    let frame = s.frame;
    s.log_raw(&format!(
        "xphost: PCM play frame={frame} channel={id} bytes={bufferSize} format={soundFormat} hz={freqHz} channels={numChannels} loop={loop_} bus={audioType}\n"
    ));
    s.sounds.insert(id, sound);
    handle(id)
}
#[unsafe(no_mangle)]
pub extern "C" fn XPLMStopAudio(fmod_channel: *mut FMOD_CHANNEL) -> FMOD_RESULT {
    i32::from(!finish(index(fmod_channel)))
}
