//! A continuous sound the plugin computes as it plays.
//!
//! `XPLMSound.h` plays finished buffers. For anything longer lived it hands
//! out the simulator's own FMOD channel groups (`XPLMGetFMODChannelGroup`)
//! and leaves the rest to FMOD. [`AudioStream`] uses that to open an FMOD
//! "user" stream: FMOD's stream thread asks a closure for samples a few
//! hundredths of a second ahead. The sound obeys the simulator's volume for
//! its bus.
//!
//! Nothing links to FMOD. The eleven functions used are looked up in the
//! `fmod.dll` the simulator has already loaded, and the two XPLM functions
//! through `XPLMFindSymbol`, so a host without them gets an error from
//! [`AudioStream::open`] and nothing else changes. The declarations follow
//! the public FMOD Core API 2.02, which X-Plane 12 ships. Another FMOD
//! version is refused.
//!
//! # Lifetime
//!
//! The simulator may rebuild its audio system. It announces that with
//! `XPLM_MSG_FMOD_BANK_UNLOADING`; drop every stream then and open new ones
//! after `XPLM_MSG_FMOD_BANK_LOADED`. Dropping a stream stops it, waits for a
//! closure call in progress and frees the closure. If the audio system is
//! already gone, dropping leaves both alone. Every method must be
//! called on the main thread, which `AudioStream` being neither `Send` nor
//! `Sync` keeps to.
use std::{
    ffi::{CStr, c_char, c_int, c_uint, c_void},
    marker::PhantomData,
    ptr,
    sync::OnceLock,
};
use windows_sys::Win32::System::LibraryLoader::{GetModuleHandleW, GetProcAddress};
use xplane_sdk_sys as xp;

/// Samples per channel in each block the closure fills.
const BLOCK: c_uint = 2048;

const OK: c_int = 0;
const LOOP_NORMAL: c_uint = 0x2;
const MODE_2D: c_uint = 0x8;
const MODE_3D: c_uint = 0x10;
const CREATE_STREAM: c_uint = 0x80;
const OPEN_USER: c_uint = 0x400;
const FORMAT_FLOAT: c_int = 5;

/// `FMOD_CREATESOUNDEXINFO`. Only the named fields are set; the rest are zero.
#[repr(C)]
struct SoundInfo {
    size: c_int,
    length: c_uint,
    file_offset: c_uint,
    channels: c_int,
    rate: c_int,
    format: c_int,
    block: c_uint,
    initial_subsound: c_int,
    subsounds: c_int,
    inclusion_list: *mut c_int,
    inclusion_count: c_int,
    read: Option<ReadFn>,
    set_position: *mut c_void,
    nonblock: *mut c_void,
    dls_name: *const c_char,
    encryption_key: *const c_char,
    polyphony: c_int,
    user: *mut c_void,
    suggested_type: c_int,
    file_open: *mut c_void,
    file_close: *mut c_void,
    file_read: *mut c_void,
    file_seek: *mut c_void,
    file_async_read: *mut c_void,
    file_async_cancel: *mut c_void,
    file_user: *mut c_void,
    file_buffer: c_int,
    channel_order: c_int,
    sound_group: *mut c_void,
    seek_position: c_uint,
    seek_unit: c_uint,
    ignore_file_system: c_int,
    queue_policy: c_uint,
    midi_granularity: c_uint,
    nonblock_thread: c_int,
    bank_guid: *mut c_void,
}

type Object = *mut c_void;
type ReadFn = unsafe extern "system" fn(Object, *mut c_void, c_uint) -> c_int;

/// The FMOD functions used, from the simulator's own copy.
struct Api {
    system_of: unsafe extern "system" fn(Object, *mut Object) -> c_int,
    version: unsafe extern "system" fn(Object, *mut c_uint) -> c_int,
    create: unsafe extern "system" fn(
        Object,
        *const c_char,
        c_uint,
        *mut SoundInfo,
        *mut Object,
    ) -> c_int,
    play: unsafe extern "system" fn(Object, Object, Object, c_int, *mut Object) -> c_int,
    user: unsafe extern "system" fn(Object, *mut *mut c_void) -> c_int,
    release: unsafe extern "system" fn(Object) -> c_int,
    stop: unsafe extern "system" fn(Object) -> c_int,
    playing: unsafe extern "system" fn(Object, *mut c_int) -> c_int,
    place:
        unsafe extern "system" fn(Object, *const xp::FMOD_VECTOR, *const xp::FMOD_VECTOR) -> c_int,
    fade: unsafe extern "system" fn(Object, f32, f32) -> c_int,
    volume: unsafe extern "system" fn(Object, f32) -> c_int,
}

/// Look up one function and give it its type.
macro_rules! symbol {
    ($module:expr, $name:literal) => {{
        // SAFETY: the module is loaded and the name is NUL-terminated.
        let found = unsafe { GetProcAddress($module, $name.as_ptr().cast()) }
            .ok_or_else(|| format!("no {}", $name.to_string_lossy()))?;
        #[expect(
            clippy::missing_transmute_annotations,
            reason = "the receiving field or binding gives the type"
        )]
        // SAFETY: the FMOD 2.02 headers declare the named export with that signature.
        let typed = unsafe { std::mem::transmute(found) };
        typed
    }};
}

impl Api {
    fn find() -> Result<Self, String> {
        let name: Vec<u16> = "fmod.dll\0".encode_utf16().collect();
        // SAFETY: the name is NUL-terminated and live for the call.
        let module = unsafe { GetModuleHandleW(name.as_ptr()) };
        if module.is_null() {
            return Err("no FMOD in this host".into());
        }
        Ok(Self {
            system_of: symbol!(module, c"FMOD_ChannelGroup_GetSystemObject"),
            version: symbol!(module, c"FMOD_System_GetVersion"),
            create: symbol!(module, c"FMOD_System_CreateSound"),
            play: symbol!(module, c"FMOD_System_PlaySound"),
            user: symbol!(module, c"FMOD_Sound_GetUserData"),
            release: symbol!(module, c"FMOD_Sound_Release"),
            stop: symbol!(module, c"FMOD_Channel_Stop"),
            playing: symbol!(module, c"FMOD_Channel_IsPlaying"),
            place: symbol!(module, c"FMOD_Channel_Set3DAttributes"),
            fade: symbol!(module, c"FMOD_Channel_Set3DMinMaxDistance"),
            volume: symbol!(module, c"FMOD_Channel_SetVolume"),
        })
    }
}

/// The functions, once found. The simulator never unloads FMOD.
fn api() -> Result<&'static Api, String> {
    static FOUND: OnceLock<Api> = OnceLock::new();
    if let Some(api) = FOUND.get() {
        return Ok(api);
    }
    let found = Api::find()?;
    Ok(FOUND.get_or_init(|| found))
}

/// The simulator's channel group for an audio bus.
fn group(bus: xp::XPLMAudioBus) -> Result<Object, String> {
    const NAME: &CStr = c"XPLMGetFMODChannelGroup";
    // SAFETY: the name is NUL-terminated and live for the call.
    let found = unsafe { xp::XPLMFindSymbol(NAME.as_ptr()) };
    if found.is_null() {
        return Err("no XPLMGetFMODChannelGroup".into());
    }
    // SAFETY: `XPLMSound.h` declares the function with this signature.
    let find = unsafe {
        std::mem::transmute::<*mut c_void, unsafe extern "C" fn(xp::XPLMAudioBus) -> Object>(found)
    };
    // SAFETY: called on the main thread, as the header asks.
    let group = unsafe { find(bus) };
    if group.is_null() {
        return Err("the audio bus is not available".into());
    }
    Ok(group)
}

/// What to open.
#[derive(Clone, Copy, Debug)]
pub struct StreamParams {
    /// The simulator bus to play on.
    pub bus: xp::XPLMAudioBus,
    /// Samples per second.
    pub rate: i32,
    /// Interleaved channels, 1 or 2.
    pub channels: i32,
    /// Placed in the world, or the same everywhere.
    pub spatial: bool,
}

type Fill = Box<dyn FnMut(&mut [f32]) + Send>;

struct Source {
    fill: Fill,
}

/// A playing stream. Dropping it stops the sound.
pub struct AudioStream {
    api: &'static Api,
    sound: Object,
    channel: Object,
    source: *mut Source,
    /// Main thread only.
    _here: PhantomData<*mut ()>,
}

impl AudioStream {
    /// Start a stream on one of the simulator's buses. `fill` is called with interleaved samples to write,
    /// from -1 to 1. The first calls come from inside `open`, later ones from
    /// FMOD's stream thread, never two at once. It must not wait for the main
    /// thread or call the simulator.
    pub fn open(
        params: StreamParams,
        fill: impl FnMut(&mut [f32]) + Send + 'static,
    ) -> Result<Self, String> {
        let group = group(params.bus)?;
        // SAFETY: the group is the simulator's live channel group for the bus.
        unsafe { Self::open_on(group, params, fill) }
    }

    /// Start a stream on a channel group.
    ///
    /// # Safety
    ///
    /// `group` is a live FMOD channel group of the loaded `fmod.dll`.
    unsafe fn open_on(
        group: Object,
        params: StreamParams,
        fill: impl FnMut(&mut [f32]) + Send + 'static,
    ) -> Result<Self, String> {
        if params.rate <= 0 || !matches!(params.channels, 1 | 2) {
            return Err("unsupported stream format".into());
        }
        let api = api()?;
        let check = |what: &str, result: c_int| match result {
            OK => Ok(()),
            code => Err(format!("{what} gave FMOD error {code}")),
        };
        let mut system = ptr::null_mut();
        // SAFETY: the group is live, as the caller promises; the output is live.
        check("system", unsafe { (api.system_of)(group, &mut system) })?;
        let mut version = 0;
        // SAFETY: the system owns the group; the output is live.
        check("version", unsafe { (api.version)(system, &mut version) })?;
        if version >> 8 != 0x202 {
            return Err(format!("FMOD {version:#x} instead of 2.02"));
        }
        let source = Box::into_raw(Box::new(Source {
            fill: Box::new(fill),
        }));
        // From here the stream's drop frees whatever exists.
        let mut stream = Self {
            api,
            sound: ptr::null_mut(),
            channel: ptr::null_mut(),
            source,
            _here: PhantomData,
        };
        // SAFETY: every field is an integer or a nullable pointer, for which zero is valid.
        let mut info: SoundInfo = unsafe { std::mem::zeroed() };
        info.size = size_of::<SoundInfo>() as c_int;
        // Ten seconds, repeated. The closure never sees the seam.
        info.length = (params.rate * params.channels * 10) as c_uint * 4;
        info.channels = params.channels;
        info.rate = params.rate;
        info.format = FORMAT_FLOAT;
        info.block = BLOCK;
        info.read = Some(read);
        info.user = source.cast();
        let space = if params.spatial { MODE_3D } else { MODE_2D };
        let mode = CREATE_STREAM | OPEN_USER | LOOP_NORMAL | space;
        // SAFETY: a user sound takes no name; `info` describes itself and is only read during
        // the call; `source` stays allocated until the sound is released.
        check("stream", unsafe {
            (api.create)(system, ptr::null(), mode, &mut info, &mut stream.sound)
        })?;
        // SAFETY: the system, sound and group are live and belong together.
        check("play", unsafe {
            (api.play)(system, stream.sound, group, 0, &mut stream.channel)
        })?;
        Ok(stream)
    }

    /// Whether the sound still plays. False after the simulator took its
    /// audio system away.
    pub fn playing(&self) -> bool {
        let mut playing = 0;
        // SAFETY: FMOD checks channel handles and reports a stale one as an error.
        unsafe { (self.api.playing)(self.channel, &mut playing) == OK && playing != 0 }
    }

    /// Whether FMOD still knows the channel, playing or not.
    fn known(&self) -> bool {
        let mut playing = 0;
        // SAFETY: as in `playing`.
        unsafe { (self.api.playing)(self.channel, &mut playing) == OK }
    }

    /// Put a spatial stream at a point in local coordinates, m, moving at
    /// `velocity`, m/s.
    pub fn place(&self, position: [f32; 3], velocity: [f32; 3]) {
        let vector = |[x, y, z]: [f32; 3]| xp::FMOD_VECTOR { x, y, z };
        // SAFETY: as in `playing`; both vectors are live for the call.
        unsafe { (self.api.place)(self.channel, &vector(position), &vector(velocity)) };
    }

    /// Scale the stream. Values above 1 amplify.
    pub fn volume(&self, volume: f32) {
        // SAFETY: as in `playing`.
        unsafe { (self.api.volume)(self.channel, volume) };
    }

    /// Full loudness up to `near` metres, then falling as distance until `far`.
    pub fn fade(&self, near: f32, far: f32) {
        // SAFETY: as in `playing`.
        unsafe { (self.api.fade)(self.channel, near, far) };
    }
}

impl Drop for AudioStream {
    fn drop(&mut self) {
        if !self.channel.is_null() && !self.known() {
            // The simulator closed or rebuilt its audio system first, which freed the sound.
            // Nothing says so for the sound itself, so leave it and the closure alone.
            return;
        }
        // SAFETY: the handles came from FMOD and are released once. Releasing the sound waits
        // for the stream thread to leave the callback and makes no later call, so the source
        // can then be freed.
        unsafe {
            if !self.channel.is_null() {
                (self.api.stop)(self.channel);
            }
            if !self.sound.is_null() {
                (self.api.release)(self.sound);
            }
            drop(Box::from_raw(self.source));
        }
    }
}

/// FMOD asks for `bytes` of samples.
unsafe extern "system" fn read(sound: Object, data: *mut c_void, bytes: c_uint) -> c_int {
    // SAFETY: FMOD gives a writable buffer of `bytes`, aligned for its sample format (float).
    let out = unsafe { std::slice::from_raw_parts_mut(data.cast::<f32>(), bytes as usize / 4) };
    out.fill(0.0);
    let _ = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
        let Ok(api) = api() else {
            return;
        };
        let mut user = ptr::null_mut();
        // SAFETY: the sound is the live one FMOD is decoding; the output is live.
        if unsafe { (api.user)(sound, &mut user) } != OK || user.is_null() {
            return;
        }
        // SAFETY: the user pointer is the `Source` given at creation. It outlives the sound, and
        // FMOD decodes one stream on one thread at a time, so this is the only reference.
        let source = unsafe { &mut *user.cast::<Source>() };
        (source.fill)(out);
    }));
    OK
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::mem::offset_of;

    #[test]
    fn sound_info_matches_fmod_2_02_on_64_bit() {
        assert_eq!(offset_of!(SoundInfo, inclusion_list), 40);
        assert_eq!(offset_of!(SoundInfo, read), 56);
        assert_eq!(offset_of!(SoundInfo, user), 104);
        assert_eq!(offset_of!(SoundInfo, file_open), 120);
        assert_eq!(offset_of!(SoundInfo, file_buffer), 176);
        assert_eq!(offset_of!(SoundInfo, bank_guid), 216);
        assert_eq!(size_of::<SoundInfo>(), 224);
    }

    /// Plays through the simulator's own FMOD into a WAV file, without the
    /// simulator or a sound card.
    #[test]
    #[ignore = "needs XPLANE_PATH"]
    fn plays_through_the_installed_fmod() {
        use std::sync::{
            Arc,
            atomic::{AtomicUsize, Ordering},
        };
        use windows_sys::Win32::System::LibraryLoader::LoadLibraryW;
        type Create = unsafe extern "system" fn(*mut Object, c_uint) -> c_int;
        type Output = unsafe extern "system" fn(Object, c_int) -> c_int;
        type Init = unsafe extern "system" fn(Object, c_int, c_uint, *const c_char) -> c_int;
        type Master = unsafe extern "system" fn(Object, *mut Object) -> c_int;
        type Plain = unsafe extern "system" fn(Object) -> c_int;

        let root = std::env::var("XPLANE_PATH").expect("XPLANE_PATH");
        let library: Vec<u16> = format!("{root}/Resources/dlls/64/fmod.dll\0")
            .replace('/', "\\")
            .encode_utf16()
            .collect();
        let file = std::env::temp_dir().join("xplane-plugin-stream.wav");
        let name = std::ffi::CString::new(file.to_str().unwrap()).unwrap();
        let count = Arc::new(AtomicUsize::new(0));
        let find = || -> Result<(), String> {
            // SAFETY: the name is NUL-terminated. FMOD's start-up code runs like any library's.
            let module = unsafe { LoadLibraryW(library.as_ptr()) };
            assert!(!module.is_null());
            let create: Create = symbol!(module, c"FMOD_System_Create");
            let output: Output = symbol!(module, c"FMOD_System_SetOutput");
            let init: Init = symbol!(module, c"FMOD_System_Init");
            let master: Master = symbol!(module, c"FMOD_System_GetMasterChannelGroup");
            let update: Plain = symbol!(module, c"FMOD_System_Update");
            let release: Plain = symbol!(module, c"FMOD_System_Release");
            // SAFETY: the calls follow the FMOD 2.02 headers, on one thread, with live arguments.
            unsafe {
                let (mut system, mut group) = (ptr::null_mut(), ptr::null_mut());
                assert_eq!(create(&mut system, 0x0002_0229), OK);
                // Written as fast as the updates come.
                assert_eq!(output(system, 5), OK);
                assert_eq!(init(system, 16, 0, name.as_ptr()), OK);
                assert_eq!(master(system, &mut group), OK);
                for spatial in [false, true] {
                    let seen = Arc::clone(&count);
                    let mut phase = 0.0_f32;
                    let stream = AudioStream::open_on(
                        group,
                        StreamParams {
                            bus: 0,
                            rate: 48_000,
                            channels: if spatial { 1 } else { 2 },
                            spatial,
                        },
                        move |out| {
                            seen.fetch_add(out.len(), Ordering::Relaxed);
                            for v in out {
                                phase = (phase + 0.01).fract();
                                *v = 0.5 * (phase * std::f32::consts::TAU).sin();
                            }
                        },
                    )?;
                    stream.fade(5.0, 1000.0);
                    stream.volume(0.9);
                    stream.place([0.0, 0.0, 3.0], [0.0; 3]);
                    let before = count.load(Ordering::Relaxed);
                    for _ in 0..200 {
                        assert_eq!(update(system), OK);
                        std::thread::sleep(std::time::Duration::from_millis(2));
                    }
                    assert!(stream.playing());
                    assert!(count.load(Ordering::Relaxed) > before + 40_000);
                }
                assert_eq!(update(system), OK);
                // The simulator may take its audio system away first.
                let params = StreamParams {
                    bus: 0,
                    rate: 48_000,
                    channels: 1,
                    spatial: false,
                };
                let late = AudioStream::open_on(group, params, |out| out.fill(0.0))?;
                assert!(late.playing() && late.known());
                assert_eq!(release(system), OK);
                assert!(!late.playing() && !late.known());
                drop(late);
            }
            Ok(())
        };
        find().unwrap();
        let written = std::fs::read(&file).unwrap();
        std::fs::remove_file(&file).unwrap();
        let loud = written[44..]
            .as_chunks::<2>()
            .0
            .iter()
            .filter(|v| i16::from_le_bytes(**v).abs() > 1000)
            .count();
        assert!(loud > 100_000, "{loud}");
    }
}
