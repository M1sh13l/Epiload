# Reviewed original-file import — 2026-12-18

The existing private repository was updated with actual project files recovered from ChatGPT Library, including attachments from previous project conversations. A connected Drive search did not identify additional standalone EpiLoad artifacts to import.

## Verification
At commit `7e6171d0fd666a038520fff60ae6a3970dcd68bb`, the GitHub main tree contained 611 files, including 601 newly imported files. These 601 files were verified individually against the GitHub tree's Git blob SHA and byte size, with no detected mismatches. The accompanying CSV also records a local SHA-256 for each imported file. The three documentation files in this follow-up and the revised README are not included in that earlier import manifest.

The import includes 433 files in the current v0.9.9 snapshot, historical application ZIP parts, original research files and independent ZIP parts, reports, presentation materials, and 24 directly stored CatBoost/joblib model files. Two compressed seed datasets were reviewed and included. Historical archives were unpacked, inspected, and re-packaged into ordinary independent ZIP parts (extract each part to a common directory for the corresponding archive). Filtered packages are not byte-identical to their source ZIPs, although retained member content was preserved except for documented redactions.

## Known gaps and safety decisions
- Sensitive identifiers, private/signature materials, suspected secret-bearing files, and unreviewed patient-level or screen data were excluded; some report student identifiers were redacted.
- Duplicate backups were not uploaded repeatedly. Some large backups, media, nested archives, and records were not fully retrieved or reviewed. This is not a guarantee of exhaustive historical coverage.
- The exclusion CSV describes file/member decisions made in the staging review; it is not an exhaustive record of every unavailable or skipped archive.
- Existing code, trained artifacts and tests were restored; this operation did not train models, run the application, execute its tests, or establish clinical validity.
- The original research documentation in this repository predates the reviewed import and should be read in that historical context.
