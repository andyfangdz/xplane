"""Measure an engine recording in crank orders.

Order 1 is once per shaft turn. A four-stroke four-cylinder engine fires at
order 2 and its harmonics, a six-cylinder at order 3, and a three-blade
propeller passes at order 3. Unequal cylinders show at the half orders. Shaft
speed is tracked from the pattern itself inside the range given, so the same
measurement works on a rendered file, on the simulator and on a recording.

    sound_orders.py wav FILE FROM TO RPM_LOW RPM_HIGH
    sound_orders.py card FOLDER        every segment recorded by sound_card.py

Levels are dB relative to the whole segment, so they compare the character of
two recordings and never their loudness.
"""
import argparse
import json
from pathlib import Path
import wave

import numpy as np

ORDERS = np.arange(1, 49) / 2
THIRDS = 1000 * 2 ** (np.arange(-15, 9) / 3)


def read(path):
    """First to last channel averaged, as floats, and the sample rate."""
    with wave.open(str(path)) as file:
        if file.getsampwidth() != 2:
            raise ValueError("Expected 16-bit samples")
        data = np.frombuffer(file.readframes(file.getnframes()), "<i2").astype(float) / 32768
        return data.reshape(-1, file.getnchannels()).mean(1), file.getframerate()


def spectra(x, rate):
    """One-second amplitude spectra, half a second apart. A sine reads its RMS."""
    n = rate
    if len(x) < n:
        raise ValueError("Use at least one second")
    window = np.blackman(n)
    frames = [np.abs(np.fft.rfft(x[i:i + n] * window)) for i in range(0, len(x) - n + 1, n // 2)]
    return np.array(frames)[:, :n // 2] * 2 / window.sum() / np.sqrt(2)


def prominence(spectrum):
    """dB above the local floor, limited so one line cannot decide alone."""
    level = 20 * np.log10(spectrum + 1e-8)
    half = 30
    centres = np.arange(0, len(level) + 5, 5)
    padded = np.pad(level, half, mode="edge")
    floor = [np.median(padded[min(c, len(level) - 1):][:2 * half]) for c in centres]
    return np.clip(level - np.interp(np.arange(len(level)), centres, floor), 0, 18)


def track(frames, low, high):
    """Shaft turns per second in each frame."""
    speeds = np.arange(low / 60, high / 60, .01)
    orders = ORDERS[:24]
    weight = np.where(orders % 1 == 0, 1., .4) * np.where(np.isin(orders, (2, 3, 4, 6)), 1.6, 1.)
    grid = np.arange(frames.shape[1])
    result = []
    for frame in frames:
        lines = prominence(frame)
        result.append(speeds[np.argmax([weight @ np.interp(orders * s, grid, lines) for s in speeds])])
    return np.array(result)


def measure(x, rate, low, high):
    frames = spectra(x, rate)
    turns = track(frames, low, high)
    grid = np.arange(frames.shape[1])
    whole = 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-12)
    levels = np.full((len(frames), len(ORDERS)), np.nan)
    for i, (frame, speed) in enumerate(zip(frames, turns)):
        for j, order in enumerate(ORDERS):
            hz = order * speed
            near = np.abs(grid - hz) < 1.2 + .006 * hz
            if hz < .45 * rate:
                levels[i, j] = frame[near].max()
    with np.errstate(all="ignore"):
        orders = 20 * np.log10(np.nanmedian(levels, 0) + 1e-9) - whole
    bands = []
    for centre in THIRDS:
        band = (grid >= centre * 2 ** (-1 / 6)) & (grid < centre * 2 ** (1 / 6))
        # A Blackman window spreads a line over 1.73 bins of power.
        bands.append(10 * np.log10((frames[:, band] ** 2).sum(1).mean() / 1.73 + 1e-14) - whole)
    return dict(rpm=float(np.median(turns) * 60), rms_db=float(whole),
                orders={str(o): round(float(v), 1) for o, v in zip(ORDERS, orders)},
                thirds={str(round(c)): round(float(v), 1) for c, v in zip(THIRDS, bands)})


def show(name, result, rpm=None):
    actual = f" (simulator {rpm:.0f})" if rpm else ""
    print(f"{name}: {result['rpm']:.0f} rpm{actual}, {result['rms_db']:.1f} dBFS")
    items = list(result["orders"].items())
    for row in (items[:12], items[12:24]):
        print("  " + " ".join(f"{k}:{v:.0f}" for k, v in row))


def card(folder):
    log = json.loads((folder / "card.json").read_text(encoding="utf8"))
    start = json.loads((folder / "audio.json").read_text(encoding="utf8"))["started_epoch"]
    x, rate = read(folder / "audio.wav")
    results = {}
    for segment in log["segments"]:
        a, b = (int((segment[k] - start) * rate) for k in ("begin", "end"))
        part, rpm = x[max(0, a):b], segment["mean"]["rpm"]
        level = 20 * np.log10(np.sqrt(np.mean(part ** 2)) + 1e-12) if len(part) else -240.
        steady = np.ptp([s["rpm"] for s in segment["trace"]]) < 60 and rpm > 500 and level > -100
        if steady:
            results[segment["name"]] = result = measure(part, rate, .8 * rpm, 1.25 * rpm)
            show(segment["name"], result, rpm)
        else:
            results[segment["name"]] = dict(rms_db=float(level))
            print(f"{segment['name']}: {level:.1f} dBFS, {rpm:.0f} rpm mean")
    (folder / "orders.json").write_text(json.dumps(results, indent=1), encoding="utf8")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    modes = parser.add_subparsers(dest="mode", required=True)
    one = modes.add_parser("wav")
    one.add_argument("file", type=Path)
    for name in ("start", "end", "low", "high"):
        one.add_argument(name, type=float)
    modes.add_parser("card").add_argument("folder", type=Path)
    args = parser.parse_args()
    if args.mode == "card":
        card(args.folder)
    else:
        x, rate = read(args.file)
        show(args.file.name, measure(x[int(args.start * rate):int(args.end * rate)], rate, args.low, args.high))


if __name__ == "__main__":
    main()
