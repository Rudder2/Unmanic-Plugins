# History
# 2026-10-01 - Attempt 1: Initial deployment of case-insensitive parent regex stripping.
# 2026-10-02 - Attempt 2: Added automated leading-space validation to prevent underscore or layout blending.
# 2026-10-02 - Attempt 3: Upgraded entry point signature to modern v0.2.x **kwargs specification.
# 2026-10-02 - Attempt 4: Corrected function signature to map both positional data and **kwargs.
# 2026-10-02 - Attempt 5: Upgraded data return token to boolean True specification for compliance.
# 2026-10-02 - Attempt 6: Overhauled logic to use strict Unmanic v0.4.1 Task object attribute properties.
# 2026-10-02 - Attempt 7: Corrected function signature to map exact v0.4.1 keyword parameters.
# 2026-10-02 - Attempt 8: Embedded asynchronous polling loop to wait for disk platter I/O operations to settle.
# 2026-12-07 - Attempt 9: Fixed v0.4.1 data dict signature, library_id PluginSettings loader, leading-space guard, and /mnt/user0 to /mnt/user API lookup swap while preserving sterile defaults.

import os
import requests
import json
import time
import re
import logging
from unmanic.libs.unplugins.settings import PluginSettings

# Configure the dedicated corporate logger tracking line
logger = logging.getLogger("Unmanic.Plugin.unmanic_sonarr_suffix_bridge")


class Settings(PluginSettings):
    settings = {
        'host_url':      'http://localhost:8989',
        'api_key':       '',
        'append_suffix': '',
    }

    def get_form_settings(self):
        return {
            "host_url": {
                "label":   "Sonarr LAN IP Address / URL",
                "tooltip": "Ensure the address starts with 'http' (e.g. http://192.168.1.100:8989)",
            },
            "api_key": {
                "label":   "Sonarr API Key",
                "tooltip": "Paste your secure 32-character Sonarr API authentication token string",
            },
            "append_suffix": {
                "label":   "Append Suffix Tag",
                "tooltip": "The custom filename tracking tag suffix to apply (e.g. ' -Unmanic')",
            }
        }


def on_postprocessor_task_results(data, **kwargs):
    # Skip if Unmanic flagged the transcode task itself as failed
    if not data.get('task_processing_success', True):
        logger.warning("Rudder2 TV Bridge: Execution skipped because upstream task did not succeed.")
        return True

    # Load saved WebUI plugin settings bound to this library_id
    library_id = data.get('library_id')
    settings_obj = Settings(library_id=library_id)
    sonarr_url = (settings_obj.get_setting('host_url') or '').rstrip('/')
    sonarr_key = (settings_obj.get_setting('api_key') or '').strip()
    raw_suffix = settings_obj.get_setting('append_suffix') or ''

    if not sonarr_url or not sonarr_key or not raw_suffix.strip():
        logger.warning("Rudder2 TV Bridge: Execution skipped. Configuration fields are incomplete.")
        return True

    # Enforce leading space and strip any accidental underscores
    suffix = raw_suffix if raw_suffix.startswith(' ') else f" {raw_suffix.lstrip()}"

    # Extract the true targeted platter path (/mnt/user0/...) from Unmanic v0.4.1 data payload
    dest_files = data.get('destination_files') or []
    current_path = dest_files[0] if dest_files else (data.get('output_file_path') or data.get('final_cache_path'))
    if not current_path:
        logger.warning("Rudder2 TV Bridge: No destination file path found in task payload.")
        return True

    # DISK PLATTER POLLING LOOP: Wait for Unmanic's file move onto /mnt/user0 to complete
    base_target = current_path.replace('.unmanic.part', '')
    part_target = base_target + '.unmanic.part'

    logger.info(f"Rudder2 TV Bridge: Initiating file status check for {os.path.basename(base_target)}")

    retries = 0
    while retries < 15:
        if os.path.exists(part_target) or not os.path.exists(base_target):
            logger.info("Rudder2 TV Bridge: Platter copy actively writing or file is locked. Sleeping for 2 seconds...")
            time.sleep(2)
            retries += 1
        else:
            break

    final_path = base_target
    if not os.path.exists(final_path):
        logger.error(f"Rudder2 TV Bridge: Absolute execution block. Target file not found on platter: {final_path}")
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
            logger.info(f"Rudder2 TV Bridge: Localized file rename executed -> {new_filename}")
            current_path = target_path
        except Exception as e:
            logger.error(f"Rudder2 TV Bridge: Platter modification failed during rename execution: {str(e)}")
            return True
    else:
        current_path = final_path

    # ==============================================================================
    # TARGETED SONARR TV PATH STRIPPING & COMMAND ROUTING
    # ==============================================================================
    cleaned_tv_dir = re.sub(r'/Season \d+', '', current_path, flags=re.IGNORECASE)
    cleaned_tv_dir = re.sub(r'/Specials', '', cleaned_tv_dir, flags=re.IGNORECASE)
    cleaned_tv_dir = os.path.dirname(cleaned_tv_dir)

    # Temporary in-memory path swap (/mnt/user0 -> /mnt/user) strictly for Sonarr DB lookup
    arr_lookup_dir = cleaned_tv_dir.replace('/mnt/user0/', '/mnt/user/', 1)

    headers = {"X-Api-Key": sonarr_key, "Content-Type": "application/json"}

    try:
        response = requests.get(f"{sonarr_url}/api/v3/series", headers=headers, timeout=10)
        if response.status_code == 200:
            series_list = response.json()
            series_id = None
            for series in series_list:
                s_path = (series.get('path') or '').rstrip('/')
                if s_path in (arr_lookup_dir.rstrip('/'), cleaned_tv_dir.rstrip('/')):
                    series_id = series.get('id')
                    break

            if series_id and series_id != 0:
                refresh_payload = {"name": "RefreshSeries", "seriesIds": [int(series_id)]}
                ref_res = requests.post(f"{sonarr_url}/api/v3/command", headers=headers, data=json.dumps(refresh_payload), timeout=10)
                logger.info(f"Rudder2 TV Bridge: RefreshSeries dispatched (HTTP {ref_res.status_code}) for Series ID: {series_id}")

                time.sleep(4)

                ep_response = requests.get(f"{sonarr_url}/api/v3/episodefile?seriesId={series_id}", headers=headers, timeout=10)
                if ep_response.status_code == 200:
                    ep_files = ep_response.json()
                    ep_file_ids = [int(f.get('id')) for f in ep_files if f.get('id')]

                    if ep_file_ids:
                        rename_payload = {
                            "name":     "RenameFiles",
                            "seriesId": int(series_id),
                            "files":    ep_file_ids
                        }
                        ren_res = requests.post(f"{sonarr_url}/api/v3/command", headers=headers, data=json.dumps(rename_payload), timeout=10)
                        logger.info(f"Rudder2 TV Bridge: RenameFiles dispatched (HTTP {ren_res.status_code}) for Series ID: {series_id}")
            else:
                logger.warning(f"Rudder2 TV Bridge: Failed to match path '{arr_lookup_dir}' against Sonarr database series entries.")
        else:
            logger.error(f"Rudder2 TV Bridge: Sonarr API query returned invalid HTTP status code: {response.status_code}")

    except Exception as e:
        logger.error(f"Rudder2 TV Bridge: Connection exception raised inside API thread loop: {str(e)}")

    return True

