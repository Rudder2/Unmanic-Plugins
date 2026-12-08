# History
# 2026-12-07 - Attempt 1 - Initial unmanic_smart_audio_filter worker plugin passing through eac3, ac3, and lossy dts untouched up to 7.1 channels while converting lossless tracks (truehd, dts-hd, pcm, flac) to AC3 640k.
# 2026-12-07 - Attempt 2 - Updated standard conversion target to 7.1 (8-channel) EAC3 @ 768k (with automatic 5.1 AC3 fallback if max_channels is set to 6) so 7.1 lossless tracks preserve full 7.1 surround without hitting AC3's 6-channel limit.
# 2026-12-07 - Attempt 3 - Locked channel-matched bitrates (8ch 7.1 EAC3 @ 768k, 6ch 5.1 AC3 @ 640k, 2ch stereo AC3 @ 384k) so 5.1 and 2.0 lossless tracks never exceed AC3 spec limits or pad phantom bits.
# 2026-12-07 - Attempt 4 - Constructed standalone Unmanic v0.4.1 data["exec_command"] FFmpeg list (copying video/subtitles while converting lossless audio streams) instead of expecting a pre-populated exec_command list from downstream plugins.

import json
import logging
import subprocess
from unmanic.libs.unplugins.settings import PluginSettings

logger = logging.getLogger("Unmanic.Plugin.unmanic_smart_audio_filter")

class Settings(PluginSettings):
    settings = {
        "bitrate_7_1": "768k",
        "bitrate_5_1": "640k",
        "max_channels": 8,
    }

    def __init__(self, *args, **kwargs):
        super(Settings, self).__init__(*args, **kwargs)
        self.form_settings = {
            "bitrate_7_1": {
                "label": "Target Bitrate for 7.1 (8ch) Converted Lossless Streams (EAC3, default 768k)",
            },
            "bitrate_5_1": {
                "label": "Target Bitrate for 5.1 (6ch) Converted Lossless Streams (AC3 max 640k)",
            },
            "max_channels": {
                "label": "Max Surround Channels for Converted Lossless Streams (8 = 7.1 Standard, 6 = 5.1)",
            },
        }

def _probe_audio_streams(file_path):
    cmd = [
        "ffprobe",
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_streams",
        "-select_streams",
        "a",
        file_path,
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=True)
        payload = json.loads(result.stdout or "{}")
        return payload.get("streams", [])
    except Exception as exc:
        logger.error("Rudder2 Smart Audio: ffprobe failed on %s: %s", file_path, exc)
        return []

def _is_lossy_passthrough(stream):
    codec = (stream.get("codec_name") or "").lower()
    profile = (stream.get("profile") or "").lower()

    if codec in ("eac3", "ac3"):
        return True

    if codec == "dts":
        lossless_markers = ("ma", "master", "hra", "high resolution", "express", "lbr")
        if any(marker in profile for marker in lossless_markers):
            return False
        return True

    return False

def on_worker_process(data, **kwargs):
    """
    Inspects all audio streams via ffprobe.
    If all audio tracks are already lossy surround (eac3, ac3, core dts), exits cleanly so downstream video transcoder copies them bit-for-bit.
    If any lossless/uncompressed track (truehd, dts-hd ma/hra, pcm_*, flac) is found, builds a standalone Unmanic v0.4.1 FFmpeg exec_command to convert lossless tracks at native channel count (7.1 -> EAC3 @ 768k, 5.1 -> AC3 @ 640k, 2.0 -> AC3 @ 384k) while copying video, subtitles, and any existing lossy audio tracks untouched.
    """
    file_in = data.get("file_in")
    file_out = data.get("file_out")
    if not file_in or not file_out:
        return data

    streams = _probe_audio_streams(file_in)
    if not streams:
        logger.info("Rudder2 Smart Audio: No audio streams detected in %s; skipping.", file_in)
        return data

    settings = Settings(library_id=data.get("library_id"))
    bitrate_7_1 = str(settings.get_setting("bitrate_7_1") or "768k").strip()
    bitrate_5_1 = str(settings.get_setting("bitrate_5_1") or "640k").strip()
    try:
        max_channels = int(settings.get_setting("max_channels") or 8)
    except ValueError:
        max_channels = 8

    needs_conversion = False
    audio_args = []

    for idx, stream in enumerate(streams):
        codec = (stream.get("codec_name") or "unknown").lower()
        profile = stream.get("profile") or ""
        channels = int(stream.get("channels") or 2)

        if _is_lossy_passthrough(stream):
            logger.info(
                "Rudder2 Smart Audio: Stream a:%d (%s %s, %dch) -> PASSTHROUGH (copy)",
                idx,
                codec,
                profile,
                channels,
            )
            audio_args.extend([f"-c:a:{idx}", "copy"])
        else:
            needs_conversion = True
            out_channels = min(channels, max_channels) if channels > 2 else channels
            if out_channels > 6:
                out_codec = "eac3"
                stream_bitrate = bitrate_7_1
            elif out_channels > 2:
                out_codec = "ac3"
                stream_bitrate = bitrate_5_1
            else:
                out_codec = "ac3"
                stream_bitrate = "384k"

            logger.info(
                "Rudder2 Smart Audio: Stream a:%d (%s %s, %dch) -> CONVERT to %s (%dch @ %s)",
                idx,
                codec,
                profile,
                channels,
                out_codec.upper(),
                out_channels,
                stream_bitrate,
            )
            audio_args.extend(
                [
                    f"-c:a:{idx}",
                    out_codec,
                    f"-ac:a:{idx}",
                    str(out_channels),
                    f"-b:a:{idx}",
                    stream_bitrate,
                ]
            )

    if not needs_conversion:
        logger.info(
            "Rudder2 Smart Audio: All %d audio stream(s) in %s are already lossy surround; no conversion required.",
            len(streams),
            file_in,
        )
        return data

    data["exec_command"] = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "info",
        "-y",
        "-i",
        file_in,
        "-strict",
        "-2",
        "-max_muxing_queue_size",
        "4096",
        "-map",
        "0:v?",
        "-c:v",
        "copy",
        "-map",
        "0:s?",
        "-c:s",
        "copy",
        "-map",
        "0:a?",
    ] + audio_args + [file_out]

    logger.info("Rudder2 Smart Audio: Dispatched standalone FFmpeg audio conversion command for %s.", file_in)
    return data
