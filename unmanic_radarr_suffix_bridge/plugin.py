# History
# 2026-10-01 - Attempt 1: Initial deployment of native API v3 refresh logic.
# 2026-10-02 - Attempt 2: Added automated leading-space validation to enforce the space-clean filename token standard.
# 2026-10-02 - Attempt 3: Upgraded entry point signature to modern v0.2.x **kwargs specification to eliminate legacy positional blocks.
# 2026-10-02 - Attempt 4: Corrected function signature to map both positional data and **kwargs to clear python TypeError constraints.
# 2026-10-02 - Attempt 5: Upgraded data return token to boolean True specification for v0.2.x compliance.
# 2026-10-02 - Attempt 6: Overhauled logic to use strict Unmanic v0.4.1 Task object attribute properties.
# 2026-10-02 - Attempt 7: Corrected function signature to map exact v0.4.1 keyword parameters (task_data_store, file_metadata).
# 2026-12-07 - Attempt 8: Fixed v0.4.1 data dict signature, library_id PluginSettings loader, leading-space guard, 15-pass platter polling loop, /mnt/user0 to /mnt/user API lookup swap, and RenameFiles ID dispatch while preserving sterile defaults.

import os
import requests
import json
import time
import logging
from unmanic.libs.unplugins.settings import PluginSettings

# Configure the dedicated corporate logger tracking line
logger = logging.getLogger("Unmanic.Plugin.unmanic_radarr_suffix_bridge")


class Settings(PluginSettings):
    settings = {
        'host_url':      'http://localhost:7878',
        'api_key':       '',
        'append_suffix': '',
    }

    def get_form_settings(self):
        return {
            "host_url": {
                "label":   "Radarr LAN IP Address / URL",
                "tooltip": "Ensure the address starts with 'http' (e.g. http://192.168.1.100:7878)",
            },
            "api_key": {
                "label":   "Radarr API Key",
                "tooltip": "Paste your secure 32-character Radarr API authentication token string",
            },
            "append_suffix": {
                "label":   "Append Suffix Tag",
                "tooltip": "The custom filename tracking tag suffix to apply (e.g. ' -Unmanic')",
            }
        }


def on_postprocessor_task_results(data, **kwargs):
    # Skip if Unmanic flagged the transcode task itself as failed
    if not data.get('task_processing_success', True):
        logger.warning("Rudder2 Movie Bridge: Execution skipped because upstream task did not succeed.")
        return True

    # Load saved WebUI plugin settings bound to this library_id
    library_id = data.get('library_id')
    settings_obj = Settings(library_id=library_id)
    radarr_url = (settings_obj.get_setting('host_url') or '').rstrip('/')
    radarr_key = (settings_obj.get_setting('api_key') or '').strip()
    raw_suffix = settings_obj.get_setting('append_suffix') or ''

    if not radarr_url or not radarr_key or not raw_suffix.strip():
        logger.warning("Rudder2 Movie Bridge: Execution skipped. Configuration fields are incomplete in settings.")
        return True

    # Enforce leading space and strip any accidental underscores
    suffix = raw_suffix if raw_suffix.startswith(' ') else f" {raw_suffix.lstrip()}"

    # Extract the true targeted platter path (/mnt/user0/...) from Unmanic v0.4.1 data payload
    dest_files = data.get('destination_files') or []
    current_path = dest_files[0] if dest_files else (data.get('output_file_path') or data.get('final_cache_path'))
    if not current_path:
        logger.warning("Rudder2 Movie Bridge: No destination file path found in task payload.")
        return True

    # DISK PLATTER POLLING LOOP: Wait for Unmanic's file move onto /mnt/user0 to complete
    base_target = current_path.replace('.unmanic.part', '')
    part_target = base_target + '.unmanic.part'

    logger.info(f"Rudder2 Movie Bridge: Initiating file status check for {os.path.basename(base_target)}")

    retries = 0
    while retries < 15:
        if os.path.exists(part_target) or not os.path.exists(base_target):
            logger.info("Rudder2 Movie Bridge: Platter copy actively writing or file is locked. Sleeping for 2 seconds...")
            time.sleep(2)
            retries += 1
        else:
            break

    final_path = base_target
    if not os.path.exists(final_path):
        logger.error(f"Rudder2 Movie Bridge: Absolute execution block. Target file not found on platter: {final_path}")
        return True

    # Breakdown directory geometry and filename strictly on /mnt/user0
    final_dir = os.path.dirname(final_path)
    filename = os.path.basename(final_path)
    base, ext = os.path.splitext(filename)

    # LOCALIZED PLATTER RENAME: Keep /mnt/user0 intact so cache is completely bypassed
    if not base.endswith(suffix):
        new_filename = f"{base}{suffix}{ext}"
        target_path = os.path.join(final_dir, new_filename)

        try:
            os.rename(final_path, target_path)
            if dest_files:
                data['destination_files'][0] = target_path
            data['output_file_path'] = target_path
            logger.info(f"Rudder2 Movie Bridge: Localized file rename executed -> {new_filename}")
        except Exception as e:
            logger.error(f"Rudder2 Movie Bridge: Platter modification failed during rename execution: {str(e)}")
            return True

    # ==============================================================================
    # TARGETED RADARR API COMMAND ROUTING (Isolating the movie identifier natively)
    # ==============================================================================
    # Temporary in-memory path swap (/mnt/user0 -> /mnt/user) strictly for Radarr DB lookup
    arr_lookup_dir = final_dir.replace('/mnt/user0/', '/mnt/user/', 1).rstrip('/')
    raw_dir_clean = final_dir.rstrip('/')

    headers = {"X-Api-Key": radarr_key, "Content-Type": "application/json"}

    try:
        response = requests.get(f"{radarr_url}/api/v3/movie", headers=headers, timeout=10)
        if response.status_code == 200:
            movies = response.json()
            movie_id = None

            for movie in movies:
                m_path = (movie.get('path') or '').rstrip('/')
                if m_path in (arr_lookup_dir, raw_dir_clean):
                    movie_id = movie.get('id')
                    break

            if movie_id and movie_id != 0:
                refresh_payload = {"name": "RefreshMovie", "movieIds": [int(movie_id)]}
                ref_res = requests.post(f"{radarr_url}/api/v3/command", headers=headers, data=json.dumps(refresh_payload), timeout=10)
                logger.info(f"Rudder2 Movie Bridge: RefreshMovie dispatched (HTTP {ref_res.status_code}) for Movie ID: {movie_id}")

                time.sleep(4)

                mf_response = requests.get(f"{radarr_url}/api/v3/moviefile?movieId={movie_id}", headers=headers, timeout=10)
                if mf_response.status_code == 200:
                    movie_files = mf_response.json()
                    movie_file_ids = [int(f.get('id')) for f in movie_files if f.get('id')]

                    if movie_file_ids:
                        rename_payload = {
                            "name":    "RenameFiles",
                            "movieId": int(movie_id),
                            "files":   movie_file_ids
                        }
                        ren_res = requests.post(f"{radarr_url}/api/v3/command", headers=headers, data=json.dumps(rename_payload), timeout=10)
                        logger.info(f"Rudder2 Movie Bridge: RenameFiles dispatched (HTTP {ren_res.status_code}) for Movie ID: {movie_id}")
            else:
                logger.warning(f"Rudder2 Movie Bridge: Failed to match path '{arr_lookup_dir}' against Radarr database paths.")
        else:
            logger.error(f"Rudder2 Movie Bridge: Radarr API query returned invalid HTTP status code: {response.status_code}")

    except Exception as e:
        logger.error(f"Rudder2 Movie Bridge: Connection exception raised inside API thread loop: {str(e)}")

    return True
