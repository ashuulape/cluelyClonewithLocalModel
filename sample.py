import threading
import io
import wave
import traceback
import numpy as np
import pyaudiowpatch as pyaudio
import speech_recognition as sr

CHUNK = 1024

recognizer = sr.Recognizer()
running = False
thread = None


def get_loopback_device(p):
    wasapi_info = p.get_host_api_info_by_type(pyaudio.paWASAPI)
    default_speakers = p.get_device_info_by_index(wasapi_info["defaultOutputDevice"])

    if not default_speakers["isLoopbackDevice"]:
        for loopback in p.get_loopback_device_info_generator():
            # Match either way: speaker name inside loopback name OR vice-versa
            if (default_speakers["name"] in loopback["name"]
                    or loopback["name"] in default_speakers["name"]):
                default_speakers = loopback
                break
        else:
            # Fall back to the first available loopback device
            for loopback in p.get_loopback_device_info_generator():
                default_speakers = loopback
                break

    return default_speakers


def float32_to_int16(data):
    """Convert raw float32 PCM bytes to int16 PCM bytes."""
    audio_f32 = np.frombuffer(data, dtype=np.float32)
    audio_f32 = np.clip(audio_f32, -1.0, 1.0)
    audio_i16 = (audio_f32 * 32767).astype(np.int16)
    return audio_i16.tobytes()


def stereo_to_mono_int16(data):
    """Downmix interleaved stereo int16 PCM bytes to mono int16."""
    samples = np.frombuffer(data, dtype=np.int16)
    # Reshape to (N, 2) and average the two channels
    mono = samples.reshape(-1, 2).mean(axis=1).astype(np.int16)
    return mono.tobytes()


def open_capture_stream(p, device):
    """
    Try to open the loopback stream as 16-bit int first (cheapest path).
    Many WASAPI loopback devices only support float32, so fall back to that
    and convert each chunk to int16 downstream.
    Returns (stream, rate, channels, is_float).
    """
    channels = device["maxInputChannels"]
    rate = int(device["defaultSampleRate"])

    try:
        stream = p.open(
            format=pyaudio.paInt16,
            channels=channels,
            rate=rate,
            input=True,
            input_device_index=device["index"],
            frames_per_buffer=CHUNK,
        )
        return stream, rate, channels, False
    except OSError as e:
        print(f"[sample.py] paInt16 open failed ({e}), retrying with paFloat32")

    stream = p.open(
        format=pyaudio.paFloat32,
        channels=channels,
        rate=rate,
        input=True,
        input_device_index=device["index"],
        frames_per_buffer=CHUNK,
    )
    return stream, rate, channels, True


def process_phrase(frames, rate, on_text, on_status):
    """Write mono int16 frames to a WAV buffer and transcribe."""
    if on_status:
        on_status("Converting speech to text...")

    wav_buffer = io.BytesIO()
    wf = wave.open(wav_buffer, "wb")
    wf.setnchannels(1)           # always mono after downmix
    wf.setsampwidth(2)           # int16 = 2 bytes
    wf.setframerate(rate)
    wf.writeframes(b"".join(frames))
    wf.close()
    wav_buffer.seek(0)

    with sr.AudioFile(wav_buffer) as source:
        audio = recognizer.record(source)

    try:
        text = recognizer.recognize_google(audio)
        on_text(text)
    except sr.UnknownValueError:
        pass
    except sr.RequestError:
        pass
    finally:
        if on_status:
            on_status("Listening...")


def listen_loop(on_text, on_status):
    global running

    try:
        p = pyaudio.PyAudio()
        device = get_loopback_device(p)

        print(f"[sample.py] Using device: {device['name']} "
              f"index={device['index']} channels={device['maxInputChannels']}")

        stream, rate, channels, is_float = open_capture_stream(p, device)

        print(f"[sample.py] Opened stream: format={'float32' if is_float else 'int16'} "
              f"rate={rate} channels={channels}")

    except Exception as e:
        traceback.print_exc()
        if on_status:
            on_status(f"Error: {e}")
        running = False
        return

    if on_status:
        on_status("Recording...")

    frames = []

    try:
        while running:
            data = stream.read(CHUNK, exception_on_overflow=False)

            # Convert float32 -> int16 if needed
            if is_float:
                data = float32_to_int16(data)

            # Downmix stereo -> mono
            if channels == 2:
                data = stereo_to_mono_int16(data)

            frames.append(data)

        # Transcribe the full recording after stop() is called
        if frames:
            process_phrase(frames, rate, on_text, on_status)

    except Exception as e:
        traceback.print_exc()
        if on_status:
            on_status(f"Error: {e}")

    finally:
        stream.stop_stream()
        stream.close()
        p.terminate()
        if on_status:
            on_status("Stopped")


def start(on_text, on_status=None):
    global running, thread
    if running:
        return
    running = True
    thread = threading.Thread(target=listen_loop, args=(on_text, on_status), daemon=True)
    thread.start()


def stop():
    global running
    running = False