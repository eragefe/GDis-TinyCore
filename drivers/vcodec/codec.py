#!/usr/bin/env python3

import re
import subprocess
import threading

from flask import Blueprint, jsonify, request

codec_bp = Blueprint("codec", __name__)

ALSA_CARD = "DAC"
ALSA_LOCK = threading.Lock()

VOLUME_CONTROLS = {
    "dac1": "DAC1 Playback Volume",
    "dac2": "DAC2 Playback Volume",
}

FILTER_CONTROL = "AK4458 Digital Filter Setting"
SOUND_MODE_CONTROL = "AK4458 Sound Mode"

FILTER_OPTIONS = [
    "Sharp Roll-Off Filter",
    "Slow Roll-Off Filter",
    "Short delay Sharp Roll-Off Filter",
    "Short delay Slow Roll-Off Filter",
    "Super Slow Roll-Off Filter",
]

SOUND_MODE_OPTIONS = [
    "Sound Mode 0",
    "Sound Mode 1",
    "Sound Mode 2",
]


def amixer(*args):
    result = subprocess.run(
        ["amixer", "-c", ALSA_CARD, *args],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=5,
    )

    if result.returncode != 0:
        message = (
            result.stderr or result.stdout or "amixer command failed"
        ).strip()
        raise RuntimeError(message)

    return result.stdout


def get_volume(control):
    output = amixer("cget", f"name={control}")

    match = re.search(r":\s*values=(\d+)\s*,\s*(\d+)", output)

    if not match:
        raise RuntimeError(f"Cannot read {control}")

    left, right = int(match.group(1)), int(match.group(2))

    if left != right:
        raise RuntimeError(f"{control}: left/right values differ")

    return left


def get_enum(control):
    output = amixer("cget", f"name={control}")
    match = re.search(r":\s*values=(\d+)", output)

    if not match:
        raise RuntimeError(f"Cannot read {control}")

    return int(match.group(1))


def set_volume(control, value):
    value = int(value)

    if not 0 <= value <= 255:
        raise ValueError("Volume must be between 0 and 255")

    amixer("cset", f"name={control}", f"{value},{value}")


def set_enum(control, value, count):
    value = int(value)

    if not 0 <= value < count:
        raise ValueError("Invalid selection")

    amixer("cset", f"name={control}", str(value))


def volume_db(value):
    return (int(value) - 255) * 0.5


@codec_bp.get("/codec")
def codec_page():
    return CODEC_HTML


@codec_bp.get("/api/codec/settings")
def codec_settings():
    try:
        with ALSA_LOCK:
            dac1 = get_volume(VOLUME_CONTROLS["dac1"])
            dac2 = get_volume(VOLUME_CONTROLS["dac2"])
            digital_filter = get_enum(FILTER_CONTROL)
            sound_mode = get_enum(SOUND_MODE_CONTROL)

        return jsonify(
            success=True,
            dac1=dac1,
            dac2=dac2,
            master=round((dac1 + dac2) / 2),
            digital_filter=digital_filter,
            sound_mode=sound_mode,
            filter_options=FILTER_OPTIONS,
            sound_mode_options=SOUND_MODE_OPTIONS,
        )

    except Exception as error:
        return jsonify(success=False, error=str(error)), 500


@codec_bp.post("/api/codec/volume")
def codec_set_volume():
    data = request.get_json(silent=True) or {}
    target = data.get("target")

    if target not in ("master", "dac1", "dac2"):
        return jsonify(success=False, error="Invalid volume target"), 400

    try:
        actual_delta = None

        with ALSA_LOCK:
            if target == "master":
                delta = int(data.get("delta"))

                if not -255 <= delta <= 255:
                    raise ValueError("Master adjustment must be between -255 and 255")

                dac1 = get_volume(VOLUME_CONTROLS["dac1"])
                dac2 = get_volume(VOLUME_CONTROLS["dac2"])

                actual_delta = max(
                    -min(dac1, dac2),
                    min(delta, 255 - max(dac1, dac2))
                )

                set_volume(VOLUME_CONTROLS["dac1"], dac1 + actual_delta)
                set_volume(VOLUME_CONTROLS["dac2"], dac2 + actual_delta)
            else:
                value = int(data.get("value"))

                if not 0 <= value <= 255:
                    raise ValueError("Volume must be between 0 and 255")

                set_volume(VOLUME_CONTROLS[target], value)

            dac1 = get_volume(VOLUME_CONTROLS["dac1"])
            dac2 = get_volume(VOLUME_CONTROLS["dac2"])

        master = round((dac1 + dac2) / 2)

        return jsonify(
            success=True,
            target=target,
            value=value if target != "master" else master,
            delta=actual_delta,
            dac1=dac1,
            dac2=dac2,
            master=master,
            db=round(volume_db(master), 1),
        )

    except (TypeError, ValueError) as error:
        return jsonify(success=False, error=str(error)), 400

    except Exception as error:
        return jsonify(success=False, error=str(error)), 500



@codec_bp.post("/api/codec/filter")
def codec_set_filter():
    data = request.get_json(silent=True) or {}

    try:
        value = int(data.get("value"))

        if not 0 <= value < len(FILTER_OPTIONS):
            raise ValueError("Invalid selection")

        with ALSA_LOCK:
            set_enum(FILTER_CONTROL, value, len(FILTER_OPTIONS))
            actual = get_enum(FILTER_CONTROL)

        return jsonify(
            success=True,
            value=actual,
            label=FILTER_OPTIONS[actual],
        )

    except (TypeError, ValueError) as error:
        return jsonify(success=False, error=str(error)), 400

    except Exception as error:
        return jsonify(success=False, error=str(error)), 500


@codec_bp.post("/api/codec/sound-mode")
def codec_set_sound_mode():
    data = request.get_json(silent=True) or {}

    try:
        value = int(data.get("value"))

        if not 0 <= value < len(SOUND_MODE_OPTIONS):
            raise ValueError("Invalid selection")

        with ALSA_LOCK:
            set_enum(SOUND_MODE_CONTROL, value, len(SOUND_MODE_OPTIONS))
            actual = get_enum(SOUND_MODE_CONTROL)

        return jsonify(
            success=True,
            value=actual,
            label=SOUND_MODE_OPTIONS[actual],
        )

    except (TypeError, ValueError) as error:
        return jsonify(success=False, error=str(error)), 400

    except Exception as error:
        return jsonify(success=False, error=str(error)), 500


CODEC_HTML = r"""
<!DOCTYPE html>
<html>
<head>
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GDis DAC Codec Control</title>

<style>
* { box-sizing: border-box; }

body {
    background: #101419;
    color: #e8edf2;
    font-family: Arial, sans-serif;
    margin: 0;
    padding: 20px;
}

.container {
    max-width: 650px;
    margin: 30px auto;
}

h1 {
    text-align: center;
    font-size: 27px;
    margin-bottom: 5px;
}

.subtitle {
    text-align: center;
    color: #8995a2;
    margin-bottom: 30px;
}

.nav {
    display: flex;
    justify-content: center;
    gap: 12px;
    margin: 0 auto 24px;
}

.nav a {
    color: #aab6c3;
    text-decoration: none;
    border: 1px solid #303b48;
    border-radius: 7px;
    padding: 10px 18px;
}

.nav a.active {
    color: white;
    background: #168f7e;
    border-color: #168f7e;
}

.card {
    background: #1b232c;
    border: 1px solid #303b48;
    border-radius: 12px;
    padding: 25px;
    margin-bottom: 18px;
}

.label {
    color: #aab6c3;
    font-size: 15px;
    margin-bottom: 12px;
}

.value {
    font-size: 32px;
    font-weight: bold;
    text-align: center;
    margin: 12px 0 20px;
}

.unit {
    font-size: 16px;
    color: #aab6c3;
}

input[type=range] {
    width: 100%;
    cursor: pointer;
    accent-color: #25b9a2;
}

.limits {
    display: flex;
    justify-content: space-between;
    color: #8995a2;
    font-size: 13px;
    margin-top: 9px;
}

select {
    width: 100%;
    padding: 13px;
    border-radius: 7px;
    border: 1px solid #465361;
    background: #101419;
    color: #e8edf2;
    font-size: 15px;
}

.status {
    text-align: center;
    color: #25b9a2;
    min-height: 20px;
    margin-top: 13px;
    font-size: 14px;
}

.footer {
    text-align: center;
    color: #66717d;
    font-size: 12px;
    margin-top: 30px;
}
</style>
</head>

<body>
<div class="container">

    <div class="nav">
        <a href="/">Crossover Settings</a>
        <a class="active" href="/codec">DAC Settings</a>
    </div>

    <h1>AK4458 DAC CONTROL</h1>
    <div class="subtitle">GDis DAC Audio Control</div>

    <div class="card">
        <div class="label">MASTER VOLUME</div>

        <div class="value">
            <span id="masterValue">---</span>
            <span class="unit" id="masterDb"></span>
        </div>

        <input type="range" id="master"
               min="0" max="255" step="1" value="255">

        <div class="limits">
            <span>Mute</span>
            <span>0 dB</span>
        </div>

        <div class="status" id="masterStatus">Loading...</div>
    </div>

    <div class="card">
        <div class="label">DAC1 VOLUME — WOOFER L/R</div>

        <div class="value">
            <span id="dac1Value">---</span>
            <span class="unit" id="dac1Db"></span>
        </div>

        <input type="range" id="dac1"
               min="0" max="255" step="1" value="255">

        <div class="limits">
            <span>Mute</span>
            <span>0 dB</span>
        </div>

        <div class="status" id="dac1Status"></div>
    </div>

    <div class="card">
        <div class="label">DAC2 VOLUME — TWEETER L/R</div>

        <div class="value">
            <span id="dac2Value">---</span>
            <span class="unit" id="dac2Db"></span>
        </div>

        <input type="range" id="dac2"
               min="0" max="255" step="1" value="255">

        <div class="limits">
            <span>Mute</span>
            <span>0 dB</span>
        </div>

        <div class="status" id="dac2Status"></div>
    </div>

    <div class="card">
        <div class="label">DIGITAL FILTER</div>
        <select id="digitalFilter"></select>
        <div class="status" id="filterStatus"></div>
    </div>

    <div class="card">
        <div class="label">SOUND MODE</div>
        <select id="soundMode"></select>
        <div class="status" id="soundStatus"></div>
    </div>

    <div class="footer">AK4458 eight-channel DAC</div>

</div>

<script>
const sliders = {
    master: document.getElementById("master"),
    dac1: document.getElementById("dac1"),
    dac2: document.getElementById("dac2")
};

let timers = {};
let masterBaseline = 0;

function dbText(value) {
    const db = (Number(value) - 255) * 0.5;

    return db <= -127.5
        ? "−127.5 dB"
        : db.toFixed(1) + " dB";
}

function showVolume(target, value) {
    sliders[target].value = value;

    document.getElementById(target + "Value").textContent = value;
    document.getElementById(target + "Db").textContent = dbText(value);
}

function setStatus(id, message) {
    document.getElementById(id).textContent = message;
}

function populateSelect(element, options) {
    element.innerHTML = "";

    options.forEach((label, index) => {
        const option = document.createElement("option");

        option.value = index;
        option.textContent = label;

        element.appendChild(option);
    });
}

async function loadCodec() {
    const response = await fetch("/api/codec/settings");
    const data = await response.json();

    if (!response.ok) {
        throw new Error(data.error || "Cannot read codec settings");
    }

    showVolume("dac1", data.dac1);
    showVolume("dac2", data.dac2);

    masterBaseline = data.master;
    showVolume("master", masterBaseline);

    setStatus(
        "masterStatus",
        "Relative adjustment; balance between DAC pairs is preserved."
    );

    populateSelect(
        document.getElementById("digitalFilter"),
        data.filter_options
    );

    document.getElementById("digitalFilter").value = data.digital_filter;

    populateSelect(
        document.getElementById("soundMode"),
        data.sound_mode_options
    );

    document.getElementById("soundMode").value = data.sound_mode;
}

async function applyVolume(target) {
    const statusId = target + "Status";
    const requestedValue = Number(sliders[target].value);

    let payload;

    if (target === "master") {
        const delta = requestedValue - masterBaseline;
        if (delta === 0) return;
        payload = {target, delta};
    } else {
        payload = {target, value: requestedValue};
    }

    setStatus(statusId, "Applying volume...");

    try {
        const response = await fetch("/api/codec/volume", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify(payload)
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || "Volume update failed");
        }

        showVolume("dac1", data.dac1);
        showVolume("dac2", data.dac2);

        masterBaseline = data.master;
        showVolume("master", masterBaseline);

        setStatus(statusId, "Volume applied");

        if (target === "master") {
            setStatus("dac1Status", "");
            setStatus("dac2Status", "");
            setStatus(
                "masterStatus",
                "Relative adjustment applied; channel balance preserved."
            );
        } else {
            setStatus(
                "masterStatus",
                "Relative adjustment; balance between DAC pairs is preserved."
            );
        }

    } catch (error) {
        setStatus(statusId, "Error: " + error.message);
        loadCodec().catch(() => {});
    }
}

Object.keys(sliders).forEach(target => {
    sliders[target].addEventListener("input", () => {
        showVolume(target, sliders[target].value);

        clearTimeout(timers[target]);

        timers[target] = setTimeout(
            () => applyVolume(target),
            250
        );
    });
});

async function applyEnum(url, elementId, statusId) {
    const element = document.getElementById(elementId);

    setStatus(statusId, "Applying...");

    try {
        const response = await fetch(url, {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({value: Number(element.value)})
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || "Setting update failed");
        }

        setStatus(statusId, "Applied: " + data.label);

    } catch (error) {
        setStatus(statusId, "Error: " + error.message);
    }
}

document.getElementById("digitalFilter").addEventListener("change", () =>
    applyEnum(
        "/api/codec/filter",
        "digitalFilter",
        "filterStatus"
    )
);

document.getElementById("soundMode").addEventListener("change", () =>
    applyEnum(
        "/api/codec/sound-mode",
        "soundMode",
        "soundStatus"
    )
);

loadCodec().catch(error => {
    setStatus("masterStatus", "Error: " + error.message);
});
</script>

</body>
</html>
"""
