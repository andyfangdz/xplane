"""Apply the G6 panel to a staged, stock-only package. See avionics.md."""

from hashlib import sha256
from pathlib import Path
import re

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
import breaker_panel
import climate
import cockpit_controls
import grips


# 11934-005 Reissue A, 2-4/5, 3-8 and 4-3. X-Plane has one bug per speed.
SPEEDS = dict(Vso=62, Vs=71, Vfe1=150, Vfem=110, Vno=164, Vne=201,
              Va=133, Vbg=100, Vx=81, Vy=96)

# Instrument markings (2-9/10). Keep the donor's horsepower and Fahrenheit
# selectors. Green_hi_FF is read-only at runtime. The plugin presents the
# altitude-dependent target separately.
LIMITS = {
    **{f"{name}_kts": value for name, value in SPEEDS.items()},
    "RSC_mingreen_ENGN": 500, "RSC_maxgreen_ENGN": 2700,
    "RSC_redline_ENGN": 2700,
    "green_hi_pwr": 215, "red_hi_pwr": 215,
    "green_lo_CHT": 240, "green_hi_CHT": 435, "red_hi_CHT": 465,
    "red_lo_CHT": 0, "yel_lo_CHT": 0, "yel_hi_CHT": 1,
    "green_lo_EGT": 1000, "green_hi_EGT": 1600,
    "green_lo_oilP": 55, "green_hi_oilP": 95,
    "red_lo_oilP": 25, "red_hi_oilP": 115,
    "green_lo_oilT": 100, "green_hi_oilT": 235,
    "red_lo_oilT": 0, "red_hi_oilT": 235, "yel_lo_oilT": 0, "yel_hi_oilT": 0,
    "green_lo_MP": 15, "green_hi_MP": 29.5, "yel_hi_MP": 0, "red_hi_MP": 35,
    "green_hi_FF": 21, "red_hi_FF": 25,
    "green_lo_gen_volt": 24.5, "green_hi_gen_volt": 32, "red_hi_gen_volt": 32,
}


def _instrument_fields(contents: bytes) -> bytes:
    remaining = {("acf/_" + name).encode(): value for name, value in LIMITS.items()}
    seen = set()
    rows = contents.splitlines(keepends=True)
    for i, row in enumerate(rows):
        fields = row.split(maxsplit=2)
        if len(fields) < 2 or fields[0] != b"P":
            continue
        if fields[1] in seen:
            raise ValueError(f"Duplicate instrument field {fields[1]}")
        if fields[1] not in remaining:
            continue
        seen.add(fields[1])
        value = remaining.pop(fields[1])
        number = str(value) if fields[1].startswith(b"acf/_yel_") else f"{value:.9f}"
        if len(fields) != 3:
            raise ValueError(f"Truncated instrument field {fields[1]}")
        float(fields[2])
        rows[i] = b"P " + fields[1] + b" " + fields[2].replace(fields[2].strip(), number.encode())
    if remaining:
        raise ValueError(f"Missing ACF instrument fields {list(remaining)}")
    return b"".join(rows)


def _native_afcs(contents: bytes) -> bytes:
    """SR20 11934-S57 pp. 27–29. Native stall input and coupled GA."""
    # Keep the pilot's engagement state on TO/GA and provide the discrete
    # stall input to X-Plane. Only the original donor values qualify.
    flags = {b"acf/_TOGA_discos_servos": (b"1", b"0"),
             b"acf/_ESP_stall_discrete": (b"0", b"1")}
    rows = contents.splitlines(keepends=True)
    found = set()
    for i, row in enumerate(rows):
        cols = row.split()
        if len(cols) < 2 or cols[0] != b"P" or cols[1] not in flags:
            continue
        key = cols[1]
        before, after = flags[key]
        if key in found or row.rstrip(b"\r\n") != b"P "+key+b" "+before:
            raise ValueError(f"Unexpected AFCS configuration {key}")
        found.add(key)
        rows[i] = row.replace(b" "+before, b" "+after, 1)
    if found != set(flags):
        raise ValueError("Missing AFCS configuration")
    return b"".join(rows)


def _standby(im: Image.Image):
    # MD302 tape. POS 131, KEY_FRAME 30 -> +502, 220 -> -296. Y is
    # downward from the top of the 1024-pixel image, 4.2 pixels per knot.
    def y(bug):
        return round(im.height / 2 + 502 - 4.2 * (SPEEDS[bug] - 30))

    # Replace only the 14-pixel strip to the left of the white ticks.
    im.paste((255, 255, 255, 0), (0, 0, 15, im.height))
    im.paste((255, 0, 0, 255), (0, 0, 14, y("Vne")))
    im.paste((232, 219, 16, 255), (0, y("Vne"), 14, y("Vno")))
    im.paste((121, 229, 95, 255), (0, y("Vno"), 14, y("Vs")))
    im.paste((255, 255, 255, 255), (0, y("Vfem"), 7, y("Vso")))


def _label(panel, center, message, size, color, width):
    # Rasterize at 4x and downsample once to keep small placard text legible.
    font = ImageFont.truetype("arialbd.ttf", size * 4)
    left, top, right, bottom = font.getbbox(message)
    mask = Image.new("L", (right - left + 8, bottom - top + 8))
    ImageDraw.Draw(mask).text((4 - left, 4 - top), message, 255, font=font)
    mask = mask.resize((min(width, round(mask.width / 4)), round(mask.height / 4)),
                       Image.Resampling.LANCZOS)
    x, y = center
    panel.paste(color, (x - mask.width // 2, y - mask.height // 2), mask)


def _console(im, lit):
    rect = 2800, 275, 3450, 575
    panel = im.crop(rect).transpose(Image.Transpose.ROTATE_90)
    ink = (6, 5, 4) if lit else (208, 208, 210)

    # Restore bare panel under donor markings from adjacent paint.
    for x0, y0, x1, y1, dy in (
        (34, 139, 146, 181, -48), (117, 197, 154, 211, -14),
        (118, 230, 154, 259, -24), (119, 274, 154, 306, 34),
        (59, 406, 118, 418, -23), (205, 405, 260, 417, -23),
    ):
        panel.paste(panel.crop((x0, y0 + dy, x1, y1 + dy)), (x0, y0))
    for x, y in ((87, 412), (232, 411)):
        _label(panel, (x, y), "28 U.S.", 11, ink, 38)
    for y, word in ((203, "ON"), (240, "BOOST"), (250, "PUMP"), (295, "OFF")):
        _label(panel, (136, y), word, 9, ink, 33)
    for i, line in enumerate(("BOOST PUMP ON FOR", "TAKEOFF, CLIMB,",
                              "MANEUVERING, LANDING", "AND TANK CHANGES")):
        _label(panel, (90, 145 + 10*i), line, 9, ink, 111)
    for i, line in enumerate(("ALTITUDE     GPH", "16,000  .....  13", "12,000  .....  15",
                              "8,000  .....  16", "4,000  .....  18", "SL  .....  20",
                              "MAX POWER FUEL FLOWS")):
        _label(panel, (94, 25 + 11*i), line, 10, ink, 115)
    im.paste(panel.transpose(Image.Transpose.ROTATE_270), rect)


def _lettering(panel, box, message, color):
    """Fill the box exactly with the inked part of the message."""
    x0, y0, x1, y1 = box
    font = ImageFont.truetype("arialbd.ttf", 200)
    ink = font.getbbox(message)
    mask = Image.new("L", (ink[2]-ink[0], ink[3]-ink[1]))
    ImageDraw.Draw(mask).text((-ink[0], -ink[1]), message, 255, font=font)
    panel.paste(color, (x0, y0), mask.resize((x1-x0, y1-y0), Image.Resampling.LANCZOS))


# Where bare weave of the same phase lies for each part of the old schedule,
# down and across. Measured by correlation on the weave left between its
# letters: 0.95 or better in every part.
_WEAVE_X = 76, 158, 240, 322
_WEAVE_Y = 380, 402, 424, 446, 468
_WEAVE = (((91, -7), (114, 9), (240, -8)), ((68, -13), (77, 7), (216, -6)),
          ((45, -9), (47, 3), (222, 10)), ((28, -8), (24, 7), (23, 6)))


def _weave(panel):
    """Take the donor's high-altitude schedule off the carbon weave.

    Replace the letters alone, so the panel keeps its own shading and has no
    patch with visible edges.
    """
    a = np.asarray(panel).astype(float)
    # The weave stays below 85. Two more pixels take the soft letter edges.
    ink = Image.fromarray(np.uint8(a.mean(2) > 92)*255).filter(ImageFilter.MaxFilter(5))
    ink = np.asarray(ink) > 0
    out = a.copy()
    for y0, y1, shifts in zip(_WEAVE_Y, _WEAVE_Y[1:], _WEAVE):
        for x0, x1, (dy, dx) in zip(_WEAVE_X, _WEAVE_X[1:], shifts):
            letter = ink[y0:y1, x0:x1]
            part, source = a[y0:y1, x0:x1], a[y0+dy:y1+dy, x0+dx:x1+dx]
            gain = part[~letter].mean() / source[~letter].mean()
            out[y0:y1, x0:x1][letter] = source[letter]*gain
    panel.paste(Image.fromarray(np.clip(np.rint(out), 0, 255).astype("uint8")))


def _identity(panel, registration):
    """Registration plate and model badge, placed from a 2019 SR20 G6 panel."""
    # A black plate below the category placard, 1.1 times its height apart
    # from the key. Lettering as light as the placards around it.
    draw = ImageDraw.Draw(panel)
    draw.rectangle((128, 387, 277, 422), (96, 96, 98))
    draw.rectangle((130, 389, 275, 420), (9, 9, 10))
    width = min(17*len(registration), 128)
    _lettering(panel, (203-width//2, 396, 203+width//2, 413), registration, (166, 166, 166))
    # The badge is level with the key. Its figures are the larger part.
    _lettering(panel, (206, 560, 253, 590), "SR", (214, 214, 216))
    _lettering(panel, (252, 547, 327, 602), "20", (214, 214, 216))


def _registration(contents: bytes) -> str:
    """The aircraft's own number, as painted on the donor's fuselage."""
    found = re.findall(rb"(?m)^P acf/_tailnum ([A-Z0-9-]{2,8})\r?$", contents)
    if len(found) != 1:
        raise ValueError("Missing registration")
    return found[0].decode("ascii")


def _panel(im, lit, registration=""):
    # Blank only the obsolete legends. The other rocker labels share this atlas.
    for x0, y0, x1, y1 in ((3145, 14, 3540, 61), (3145, 88, 3439, 117),
                           (3670, 145, 3714, 165)):
        im.paste(im.crop((x0-5, y0, x0, y1)).resize((x1-x0, y1-y0)), (x0, y0))
    if lit:
        return

    # The pilot's panel carries the normal-category placard, not the SR22's
    # high-altitude speed reduction schedule.
    rect = 10, 2100, 760, 2495
    left = im.crop(rect).transpose(Image.Transpose.ROTATE_270)
    _weave(left)
    _identity(left, registration)
    left.paste(left.crop((254, 146, 281, 160)), (254, 128))
    _label(left, (268, 136), "133", 13, (166, 166, 166), 24)
    im.paste(left.transpose(Image.Transpose.ROTATE_90), rect)

    rect = 638, 430, 1198, 800
    caps = im.crop(rect).transpose(Image.Transpose.ROTATE_90)
    caps.paste(caps.crop((136, 259, 204, 266)).resize((68, 14)), (136, 245))
    _label(caps, (169, 252), "133 KIAS", 12, (182, 182, 183), 60)
    im.paste(caps.transpose(Image.Transpose.ROTATE_270), rect)

    rect = 3125, 130, 3400, 266
    plate = im.crop(rect).transpose(Image.Transpose.ROTATE_90)
    plate.paste(plate.crop((13, 78, 134, 86)).resize((121, 153)), (13, 39))
    for y, line in ((49, "DAY / NIGHT   VFR / IFR"), (60, "WITH REQUIRED EQUIPMENT"),
                    (89, "FLIGHT INTO KNOWN ICING"), (101, "IS PROHIBITED"),
                    (136, "OPERATE PER AIRPLANE"), (147, "FLIGHT MANUAL")):
        _label(plate, (73, y), line, 8, (169, 169, 169), 115)
    im.paste(plate.transpose(Image.Transpose.ROTATE_270), rect)


def _switches(obj: str) -> str:
    """Remove the same six switches from click geometry and visible mesh."""
    obsolete = {
        "laminar/sr22/switch/ice_protect", "laminar/sr22/switch/ice_norm_high",
        "laminar/sr22/switch/ice_max", "sim/cockpit2/ice/tks_backup_pump",
        "sim/cockpit2/ice/ice_window_heat_on",
        "sim/cockpit2/switches/generic_lights_switch[12]",
    }
    for ref in obsolete:
        marker = "\t" + ref + "\n"
        if obj.count(marker) != 1:
            raise ValueError(f"Unexpected switch geometry for {ref}")
        index = obj.index(marker)
        start = obj.rindex("\tANIM_begin\n", 0, index)
        end = obj.index("\tANIM_end\n", index) + len("\tANIM_end\n")
        obj = obj[:start] + obj[end:]
    return obj


def _electrical(contents: bytes) -> bytes:
    """POH 7-49, 7-50, 7-72, 7-73. Distribution M1=1, M2=2, ESS=4."""
    for name, old, mask in (("efis_1", 4, 6), ("efis_2", 1, 3), ("g_AHRS", 1, 4),
                            ("g_magmtr", 2, 4), ("adc_comp2", 0, 2)):
        key = f"P acf/_esys_bus_bit_add/rel_{name} ".encode()
        contents, n = re.subn(rb"(?m)^" + key + str(old).encode() + rb"(?=\r?$)",
                              key + str(mask).encode(), contents)
        if n != 1:
            raise ValueError(f"Unexpected stock bus assignment for {name}")
    # Native masks supply the screen. Assign the load separately so an
    # energized MFD A is preferred even when B has a higher voltage.
    key = b"P acf/_esys_amperage/rel_efis_2 "
    if contents.count(key + b"5.000000000") != 1:
        raise ValueError("Unexpected MFD draw")
    contents = contents.replace(key + b"5.000000000", key + b"0.000000000")
    # Standby panel only. Separate pressure instruments, independent electric
    # gyro (already separate from the G1000), ESS 1 and MAIN 1 power.
    for source, count in ((b"airspeed_kts", 3), (b"altitude_ft", 21), (b"barometer_setting_in_hg", 1)):
        key = source + b"_pilot"
        if contents.count(key) != count:
            raise ValueError(f"Unexpected standby layout {source}")
        contents = contents.replace(key + b"[2]", key).replace(key, source + b"_stby")
    if contents.count(b"BUS_SRC 1073741827") != 55:
        raise ValueError("Unexpected standby power mask")
    return contents.replace(b"BUS_SRC 1073741827", b"BUS_SRC 1073741830")


def _displays(obj: str) -> str:
    """Apply the same redundant feeds to the native 3-D screens."""
    obj, count = re.subn(
        r"(ATTR_cockpit_device\s+G1000_(PFD1|MFD)\s+)\d+(\s+)-1(\s+1\b)",
        lambda m: m[1] + ("6" if m[2] == "PFD1" else "3") + m[3] + "1" + m[4], obj)
    if count != 2:
        raise ValueError("Missing stock X1000 device")
    return obj


def _pump(obj: str) -> str:
    """Re-key visible and clickable rocker geometry to the two end stops."""
    obj, count = re.subn(
        r"(laminar/sr22/switch/boost_pump\n\s*ANIM_rotate_key\s+1\s+\S+\n)"
        r"\s*ANIM_rotate_key\s+0\s+\S+\n\s*ANIM_rotate_key\s+-1\s+(\S+)",
        r"\1\tANIM_rotate_key\t0\t\2", obj)
    if count != 1:
        raise ValueError("Missing three-position donor pump")
    return obj


def _systems(lua: str) -> str:
    """Retain FMOD switch datarefs, remove TKS commands and actuator writes."""
    start = lua.index("function sr22_tks_max_CMDhandler")
    end = lua.index("function sr22_air_con_toggle_CMDhandler", start)
    lua = lua[:start] + """
function sr22_boost_pump_up_CMDhandler(phase, duration)
    if phase == 0 then simDR_fuel_pump = 1 end
end

function sr22_boost_pump_dn_CMDhandler(phase, duration)
    if phase == 0 then simDR_fuel_pump = 0 end
end

""" + lua[end:]
    lua = re.sub(r"(?m)^(local sr22_tks_max_target|simDR_tks_|simCMD_tks_|"
                 r"sr22CMD_tks_|\tsr22_tks_max = ).*\n", "", lua)
    # Preserve dedicated ON/OFF hardware bindings. There is no PRIME detent.
    start = lua.index("function handleBoostPumpBoost")
    end = lua.index("function handleFuelSelLeftOff", start)
    lua = lua[:start] + """
create_command("laminar/sr22/switch/boost_pump_boost", "Boost pump on", sr22_boost_pump_up_CMDhandler)
create_command("laminar/sr22/switch/boost_pump_off", "Boost pump off", sr22_boost_pump_dn_CMDhandler)

""" + lua[end:]
    # The G6's INSTRUMENT dimmer has a daytime detent and a separate night
    # range. Brightness endpoints are estimates, not calibrated luminance.
    start = lua.index("function sr22_G1000_bezel_auto_bright()")
    end = lua.index("\nend", start)
    lua = lua[:start] + """
sr20_dimmer = find_dataref("sim/cockpit2/switches/instrument_brightness_ratio[0]")
function sr22_G1000_bezel_auto_bright()
    sr22_boost_pump_pos = simDR_fuel_pump == 1 and 1 or 0
    if IN_REPLAY == 1 then return end
    local knob = sr20_dimmer
    if knob <= 0.001 then
        simDR_G1000_screen_brt = sr22_rescale(-6, 0.8, 6, 1, simDR_sun_position)
        simDR_G1000_bezel_brt = 0
        simDR_indicator_lights = 1
    else
        simDR_G1000_screen_brt = 0.12 + 0.50 * knob
        simDR_G1000_bezel_brt = knob
        simDR_indicator_lights = 0.10 + 0.90 * knob
    end
""" + lua[end:]
    lua = lua.replace("\tsimDR_G1000_screen_brt = 1\n",
                      "\tsr20_dimmer = 0\n\tsimDR_G1000_screen_brt = 1\n")
    # Leave the indicators dark in transit. Allow actuator round-off at stops.
    for at, gate in (("0", "< 0.001"), ("0.5", "> 0.499 and simDR_flap_ratio < 0.501"),
                     ("1", "> 0.999")):
        lua = lua.replace(f"simDR_flap_ratio == {at} then", f"simDR_flap_ratio {gate} then")
    # Native switch 0 is auto/off. Both lower detents must run even
    # without A/C. The plugin adds the speed-dependent part of the draw.
    lua = re.sub(r"(sr22_climate_fan_speed = 1\s+simDR_fan_speed = )0", r"\g<1>1", lua)
    # The FLAPS circuit also feeds all three indicators (POH 7-23).
    lua = lua.replace("local flap_up = 0", """local flap_up = 0
    local flap_power = sr20_main2 > 12 and sr20_flap_circuit ~= 6""")
    lua = lua.replace("if simDR_flap_ratio < 0.001 then",
                      "if not flap_power then flap_up = 0\n    elseif simDR_flap_ratio < 0.001 then")
    if "elseif simDR_flap_ratio < 0.001" not in lua:
        raise ValueError("Missing flap light logic")
    # A passive COM 1 path cannot light the unpowered GMA buttons. The
    # native bus and master are a fallback when the Field model is off.
    def lamp(m):
        return m[1] + "sr20_audio_level"
    lua, count = re.subn(r"(?m)^([ \t]*sr22_audio_\w+\s*=[^\n]*\*\s*)simDR_indicator_light_level",
                         lamp, lua)
    if count != 7 or lua.count("local marker_audio = 0") != 1:
        raise ValueError("Missing audio annunciator logic")
    lua = lua.replace("local marker_audio = 0", """local marker_audio = 0
    local audio_power = sr20_main2 > 12 and simD_avionics == 1
    if sr20_elec_ready == 1 then audio_power = sr20_gma_power == 1 end
    local sr20_audio_level = audio_power and simDR_indicator_light_level or 0""")
    edge = "function sr22_edge_lighting()"
    if lua.count(edge) != 1:
        raise ValueError("Missing recognition light controller")
    # Keep the original switch and its individual wingtip emitters.
    # With Field disabled the native bus and radar altitude logic still works.
    lua = lua.replace(edge, edge + """
    if sr20_elec_ready == 1 then
        simDR_edge_lighting = sr20_halo_level
        return
    end""")
    return """sr20_main2 = find_dataref("sim/cockpit2/electrical/bus_volts[1]")
sr20_elec_ready = find_dataref("sr20g6/field/electrics_ready")
sr20_halo_level = find_dataref("sr20g6/field/halo_level")
sr20_gma_power = find_dataref("sr20g6/field/audio_powered")
sr20_flap_circuit = find_dataref("sim/operation/failures/rel_flap_act")
""" + cockpit_controls.systems(lua)


# Source fingerprints guard UV bounds, switch hierarchy and script hooks.
_TAPE = "cockpit_3d/generic/ASI_tape-1.png"
_LUA = "plugins/xlua/scripts/SR22.systems/SR22.systems.lua"
_COCKPIT = "SR22_cockpit.obj"
_CONSOLE = "objects/SR22_int1.obj"
_PANEL = "objects/SR22_int2.obj"
_GARMIN = "objects/garmins.obj"
_STOCK = {
    climate.PATH: climate.STOCK,
    cockpit_controls.SCREEN_BASE: "e8330e09376f327e235ad0d645aff4503c033800e5984ed1be1d9f958fc48fad",
    _GARMIN: "0847d650b9b91cffd35a7407147156b98976c0a2202d46b7c4b9755d806b0daf",
    _TAPE: "8af7a07e0de0d9bcc86a8e32381a4eeb4f1def051bb8719a3749f44118fbf2a8",
    _LUA: "a92cc329d677059f303849986146d4bcf586c073b68f7d62b3b85bb84efaf6f0",
    _COCKPIT: "aae01a52a6a3ebd4fde4686e32facd526777a279a0ae5dc5ef52814df0dcdee7",
    _CONSOLE: "41c663b926d4561df0511ec895da04ca78a4b13bf245e0cd8852e39006c7face",
    _PANEL: "a3ff8ca2c333caf8c0598fb0ca71960b1b010a7cccc871182978742e7dc6fb70",
    "objects/int1.png": "5099eaac134f041568532c16b39fd531034e513039c3e4863b3c009919956da5",
    "objects/int1_LIT.png": "493374213daf7baf48561fd9b117da005bd1560f6266341b39502edfa44d1938",
    "objects/int2.png": "89fa74898d2ba0a96173169f49631bb1195ddce0cb92a5ed1dddca1c80a7a006",
    "objects/int2_LIT.png": "9004b6fb7fce1ceca44ae53e99c59fb4200dfdbcd48bb1bb28975be1bfab95a8",
}


def convert(package: Path):
    acf = package / "SR20_G6.acf"
    if (package / "Cirrus SR22.acf").exists() or not acf.is_file():
        raise ValueError("Convert only an SR20 staging package")
    for rel in (*_STOCK, acf.name):
        path = package / rel
        if not path.resolve().is_relative_to(package.resolve()) or path.stat().st_nlink > 1:
            raise ValueError(f"Expected an independent copy of {rel}")
    for relative, digest in _STOCK.items():
        if sha256((package / relative).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Unexpected stock panel file {relative}")
    registration = _registration(acf.read_bytes())
    acf.write_bytes(_native_afcs(_electrical(_instrument_fields(acf.read_bytes()))))
    # Measure the donor breaker caps before the console is edited.
    panel = breaker_panel.Panel((package / _CONSOLE).read_text(encoding="latin1"))
    for rel, edit in ((_COCKPIT, lambda s: cockpit_controls.clicks(_pump(_switches(s)), panel)),
                      (_CONSOLE, lambda s: panel.console(cockpit_controls.console(_pump(s)))),
                      (_PANEL, lambda s: cockpit_controls.static_knob(_switches(s))),
                      (_LUA, _systems), (_GARMIN, _displays), (climate.PATH, climate.lights)):
        path = package / rel
        text = edit(path.read_text(encoding="latin1"))
        if rel in (_COCKPIT, _CONSOLE, _PANEL):
            text = grips.linkage(text)
        if rel == _PANEL:
            text = grips.shafts(text)
        path.write_text(text, encoding="latin1", newline="\n")
    for rel in _STOCK:
        if rel.endswith(".png") and rel != cockpit_controls.SCREEN_BASE:
            path = package / rel
            with Image.open(path) as im:
                if rel == _TAPE:
                    _standby(im)
                elif "int1" in rel:
                    _console(im, "_LIT" in rel)
                    if rel == "objects/int1.png":
                        breaker_panel.labels(im)
                else:
                    _panel(im, "_LIT" in rel, registration)
                im.save(path, compress_level=3)
