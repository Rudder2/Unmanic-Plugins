# Rudder2 Enterprises LLC — Unmanic Custom Plugin Suite

Production-tested **Unmanic (v2 / v0.4.1+)** plugins built for automated Sonarr/Radarr suffix tagging, upgrade-loop lockout, automatic Media Management schema renaming, unRAID `/mnt/user0/` zero-cache-wear array workflows, and smart conditional surround audio routing.

---

## Included Plugins

### 1. Sonarr Suffix & Refresh Bridge (`unmanic_sonarr_suffix_bridge`)
* **Hook:** `on_postprocessor_task_results`
* **Purpose:** Eliminates infinite download/upgrade loops in **Sonarr (API v3)** and automatically renames transcoded episodes to match your configured Sonarr naming convention.
* **Key Features:**
  * Polls post-processor file copy completion before renaming so partial copies are never touched.
  * Appends a configurable custom suffix (default: ` -Unmanic`) directly to the transcoded episode filename.
  * Cleans deep nested season directories and translates unRAID `/mnt/user0/` direct-array paths to `/mnt/user/` in memory for accurate Sonarr API matching.
  * Dispatches targeted `RefreshSeries` and `RenameFiles` API v3 commands so Sonarr parses the new MediaInfo (`HEVC`, `AC3`, etc.), rebuilds the filename according to your configured Sonarr Media Management naming schema, and locks the episode via Custom Format scoring (`+10000` / `+12000`).

### 2. Radarr Suffix & Refresh Bridge (`unmanic_radarr_suffix_bridge`)
* **Hook:** `on_postprocessor_task_results`
* **Purpose:** Eliminates infinite download/upgrade loops in **Radarr (API v3)** and automatically renames transcoded movies to match your configured Radarr naming convention.
* **Key Features:**
  * Waits for post-processor file copy completion before modifying filenames.
  * Appends a configurable custom suffix (default: ` -Unmanic`) to the transcoded movie file.
  * Translates unRAID `/mnt/user0/` direct-array paths to `/mnt/user/` in memory for Radarr movie lookups.
  * Dispatches targeted `RefreshMovie` and `RenameFiles` API v3 commands so Radarr updates MediaInfo (`HEVC`, `EAC3`, `AC3`, etc.), rebuilds the filename according to your configured Radarr Media Management naming schema, and locks the movie via Custom Format scoring (`+9000` / `+10000`).

### 3. Smart Lossless-to-7.1 Audio Filter (`unmanic_smart_audio_filter`)
* **Hook:** `on_worker_process`
* **Purpose:** Strips multi-gigabyte lossless audio bloat (`TrueHD`, `DTS-HD MA/HRA`, `LPCM`, `FLAC`) while passing through lossy surround tracks (`EAC3`, `AC3`, core `DTS`) bit-for-bit untouched up to `7.1` channels.
* **Key Features:**
  * Probes every audio stream via `ffprobe` prior to video encoding.
  * **Lossy Surround Passthrough (`copy`):** Leaves `EAC3`, `AC3`, and standard lossy `DTS` untouched (`2.0`, `5.1`, or `7.1`).
  * **Channel-Matched Lossless Conversion:** Converts lossless/uncompressed streams at their exact source channel count with zero phantom upmixing:
    * `7.1` (`8ch`) -> `EAC3` @ `768k` (configurable)
    * `5.1` (`6ch`) -> `AC3` @ `640k` (configurable)
    * `2.0` (`2ch`) -> `AC3` @ `384k`

---

## Installation

### Option A: Install via `.zip` Release Package
1. Download the desired plugin `.zip` archive from the **[Releases](../../releases)** page.
2. Open **Unmanic -> Settings -> Plugins -> Install plugin from file**.
3. Select the downloaded `.zip` archive and click **Upload**.
4. Enable the plugin inside your target Library's **Worker** or **Post-Processor** flow and enter your Sonarr/Radarr URL and API key.

### Option B: Recommended Worker & Post-Processor Flow
* **Movies Library:**
  1. `Re-order audio streams by language`
  2. `Re-order subtitle streams by language`
  3. `Smart Lossless-to-7.1 Audio Filter` (`unmanic_smart_audio_filter`)
  4. `Transcode Video Files` (with `-c:a copy`)
  5. **Post-Processor:** `Radarr Suffix & Refresh Bridge` (`unmanic_radarr_suffix_bridge`)
* **TV Shows Library:**
  1. `Re-order audio streams by language`
  2. `Re-order subtitle streams by language`
  3. `Audio Encoder AC3` (`5.1 @ 448k`)
  4. `Transcode Video Files`
  5. **Post-Processor:** `Sonarr Suffix & Refresh Bridge` (`unmanic_sonarr_suffix_bridge`)

---

## Sonarr / Radarr Custom Format Lockout Setup
To prevent Sonarr or Radarr from re-downloading a higher-bitrate release after Unmanic compresses a file:
1. Create a **Custom Format** named `Unmanic Complete` with a **Release Title** regex condition matching `-Unmanic` (or your chosen custom suffix).
2. Assign that Custom Format a score of **`+10000`** (or **`+12000`**) in your Quality Profile.
3. Set **Upgrade Until Custom Format Score** to **`9000`** (providing a 1,000-point buffer against negative release-group/codec penalties).

---

## License
MIT License — Copyright (c) 2026 Rudder2 Enterprises LLC
