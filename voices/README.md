# Adding a reference voice

The backend voice list is maintained separately in `registry.json`.

## Add a voice

1. Add the reference audio file to this folder (`voices/`).
2. Use a unique filename such as `23_new_voice_adult_woman.mp3` (two-digit number, lowercase letters, numbers and underscores; MP3 only).
3. Add one entry to `registry.json`:
   ```json
   {
     "name": "NewVoice",
     "file": "23_new_voice_adult_woman.mp3"
   }
   ```
4. Add the matching display entry to the frontend `voices.js` list so it appears in the voice picker.
5. Run the GitHub Actions checks before merging or deploying.

Names and filenames must be unique. The worker validates the registry and fails closed if it is malformed. The worker reads this registry when its module loads, so a newly added voice becomes available to a newly built/deployed worker; changing this file alone does not update an already-running deployment.

Do not add private or unlicensed recordings. Do not upload user scripts or test real generation as part of registry changes.
