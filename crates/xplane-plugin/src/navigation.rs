//! Safe owned snapshots of X-Plane's FMS entries. Calls remain on the SDK thread.
use std::{ffi::CStr, ptr};
use xplane_sdk_sys::{
    XPLM_NAV_NOT_FOUND, XPLMFindSymbol, XPLMGetFMSFlightPlanEntryInfo, XPLMGetVersions,
    XPLMLoadFMSFlightPlan, xplm_Nav_Unknown,
};

use crate::xplm;

#[derive(Debug, Clone)]
pub struct FmsEntry {
    pub identifier: String,
    pub latitude: f32,
    pub longitude: f32,
}
pub fn fms_entries(plan: i32) -> Vec<FmsEntry> {
    if !(0..4).contains(&plan) {
        return Vec::new();
    }
    let count = xplm::count_fms_flight_plan_entries(plan);
    (0..count)
        .map(|i| {
            let mut id = [0_i8; 256];
            let mut latitude = 0.0;
            let mut longitude = 0.0;
            // SAFETY: buffers satisfy SDK sizes; unused output pointers may be null.
            unsafe {
                XPLMGetFMSFlightPlanEntryInfo(
                    plan,
                    i,
                    ptr::null_mut(),
                    id.as_mut_ptr(),
                    ptr::null_mut(),
                    ptr::null_mut(),
                    &mut latitude,
                    &mut longitude,
                )
            };
            let identifier = crate::plugin::read_c_buffer(&id);
            FmsEntry {
                identifier,
                latitude,
                longitude,
            }
        })
        .collect()
}
/// What one flight-plan entry points at.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct FmsFix {
    /// The entry's `XPLMNavType`; `xplm_Nav_Unknown` for an entry X-Plane
    /// did not describe.
    pub nav_type: i32,
    /// Its navigation reference, or `XPLM_NAV_NOT_FOUND`.
    pub nav_ref: i32,
    /// Degrees north, or NaN when X-Plane did not report a position.
    pub latitude: f32,
    /// Degrees east, or NaN when X-Plane did not report a position.
    pub longitude: f32,
}
/// `XPLMGetFMSFlightPlanEntryInfo(plan, index, &type, null, &ref, null, &lat, &lon)`.
/// A plan outside `XPLMNavFlightPlan` gives the unknown entry without a call.
/// The index is passed as it is (module note on flight-plan indices).
pub fn fms_fix(plan: i32, index: i32) -> FmsFix {
    let mut nav_type = xplm_Nav_Unknown;
    let mut nav_ref = XPLM_NAV_NOT_FOUND;
    let mut latitude = f32::NAN;
    let mut longitude = f32::NAN;
    if (0..4).contains(&plan) {
        // SAFETY: the four outputs are live for the call; unused output pointers may be null.
        unsafe {
            XPLMGetFMSFlightPlanEntryInfo(
                plan,
                index,
                &mut nav_type,
                ptr::null_mut(),
                &mut nav_ref,
                ptr::null_mut(),
                &mut latitude,
                &mut longitude,
            )
        };
    }
    FmsFix {
        nav_type,
        nav_ref,
        latitude,
        longitude,
    }
}
/// Whether the host reports SDK 4.1 or later and resolves the flight-plan
/// functions [`fms_fix`], [`fms_destination`] and the entry count rely on.
/// Some test hosts implement only part of the 4.1 navigation API.
pub fn fms_plan_api_available() -> bool {
    let (mut sim_version, mut sdk_version, mut host) = (0, 0, 0);
    // SAFETY: all three outputs are live for the call.
    unsafe { XPLMGetVersions(&mut sim_version, &mut sdk_version, &mut host) };
    if sdk_version < 410 {
        return false;
    }
    const NAMES: [&CStr; 4] = [
        c"XPLMCountFMSFlightPlanEntries",
        c"XPLMGetDestinationFMSFlightPlanEntry",
        c"XPLMGetFMSFlightPlanEntryInfo",
        c"XPLMGetGPSDestination",
    ];
    NAMES.iter().all(|name| {
        // SAFETY: the name is NUL-terminated and live for the call; the address is only compared with null.
        !unsafe { XPLMFindSymbol(name.as_ptr()) }.is_null()
    })
}
pub fn fms_destination(plan: i32) -> i32 {
    if !(0..4).contains(&plan) {
        return -1;
    }
    xplm::destination_fms_flight_plan_entry(plan)
}
pub fn set_fms_destination(plan: i32, index: i32) -> bool {
    if !(0..4).contains(&plan) || index < 0 {
        return false;
    }
    // Validate the index against the current plan on the same thread.
    if index >= xplm::count_fms_flight_plan_entries(plan) {
        return false;
    }
    xplm::set_destination_fms_flight_plan_entry(plan, index);
    true
}
/// Returns whether the request was dispatched. XPLM reports no load result;
/// callers must read the resulting entries before activating navigation.
pub fn load_fms_plan(plan: i32, text: &str) -> bool {
    if !(0..4).contains(&plan) {
        return false;
    }
    let Ok(size) = u32::try_from(text.len()) else {
        return false;
    };
    let text = crate::c_string(text);
    // SAFETY: sized, NUL-terminated buffer remains live through the SDK call.
    unsafe { XPLMLoadFMSFlightPlan(plan, text.as_ptr(), size) };
    true
}
