### Data Refresh

A signed-in operator uploads the two newest ECMC GIS archives (`OWP_SHP.ZIP`
and `WELLS_SHP.ZIP`) with their as-of date. A background job then:

1. **Validates** the files: real shapefile archives, size-capped, read in
   memory and saved under fixed names.
2. **Builds the model features:** rebuilds the list of sites and all 22 features.
   Inspections are carried forward from the last inspection export, with the baseline
   snapshot's cutoff date.
3. **Scores** every site with the same trained model. Nothing is retrained.
4. **Compares and publishes:** finds new, removed and changed sites, then
   switches readers to the new snapshot in one step.

If any step fails, the active data stays as it was, so reviewers never see a
failed upload. Uploading files that are already published is recognized as a
duplicate. **Restore baseline** switches back to the baseline snapshot, and
published snapshots survive a server restart. To check the rebuild,
the baseline snapshot was rebuilt from its own raw files and matched the
original exactly for all 2,263 sites.
