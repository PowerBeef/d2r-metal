# Mac game update rehearsal

Use a matching, isolated Mac checkout. Follow the [release gates](../CODEX.md#public-installer-and-release-checks) and [launcher checks](../LAUNCHER.md#for-maintainers). Record build numbers, product, commit, asset hashes, launcher identity and verdicts privately. Never use a player installation for this procedure.

## Check the transition

1. Start with the verified latest release and its tools. For this migration the baseline is v2.1.0, build 860, product `3.3.94012-r54`, game 1.0.34.0. The new Mac profile requires `3.4.95035-r55` and game 1.0.35.0. Run `python3 dm/tools/test_release_identity.py` in each appropriate source tree before packaging. The candidate launcher, guides, game data, checksums and executable must agree.
2. Use distinct runtime versions. The first release that needs different game data must require its own launcher build. This prevents earlier launchers from installing the new runtime with the old file picker. Keep that minimum in later releases, including launcher-only fixes. For a local migration rehearsal set `--min-build current`. Signed distribution needs separate approval.
3. Compare the actual manifests. The metadata check below does not authenticate either package. The release script also verifies the prior manifest with the launcher's public keys, calculates the minimum before building and checks the complete candidate before signing its manifest.

```sh
python3 dm/tools/upgrade_manifest.py "$OLD/manifest.json" --candidate "$NEW/manifest.json"
python3 dm/tools/upgrade_manifest.py "$NEW/manifest.json" --runtime-archive "$NEW/$RUNTIME_NAME"
```

Set `RUNTIME_NAME` to the archive filename in the new feed. The release script runs the second command on every newly packed runtime. It checks the file name, size and checksum, then reads the single root manifest directly from the archive. It compares the game product, build, commit, shader chain, minimum macOS, team and asset versions with the feed. A successful comparison still needs separate signature verification.

## Rehearse with disposable copies

Run `dm/verify/dev.sh storage` before creating a new candidate. Follow the [storage checklist](../CODEX.md#storage-and-duplicate-test-apps).
For clean-install evidence, set `DM_LAUNCHER_TEST_ROOT` to an empty, dedicated directory under the candidate’s
`.noindex` folder. The resulting app is `Apps.noindex/D2R Metal.app`. Keep this root through the launch checks.

- Use separate roots for a clean installation and an upgrade. Each gets its own test bundle identifier and application support directory. In the launcher, set `DM_LAUNCHER_ROOT`, `DM_LAUNCHER_BUNDLE_ID` and `DM_LAUNCHER_FEED`. Test Play writes under `<test root>/TestSupport`. The game harness needs its own copied save and explicit test support location.
- Create an offline character on the old version. Put distinct amounts of gold on the character and in the stash. Open the stash, save explicitly, quit and verify both amounts without overrides on relaunch. Keep this complete save tree read-only as the reference. Use copies for each run.
- Close both apps. Compare the reference and installed test copy before and after **each installer operation**. The checker requires a character, shared stash and settings. It rejects missing, empty or linked required files and changes to file paths or bytes.

```sh
python3 dm/verify/upgrade_check.py "$OLD_SAVE_COPY" "$TEST_ROOT/TestSupport/save"
```

- With only old game data, check Play, the required version, Update, Back, and Play again. Offer the old update folder and check that installation is refused before state, app or save changes. Try an unavailable feed. Confirm that an already running game blocks repair.
- On a fresh root, run the opt-in `installFromFeed` test and open a copy of the character. In the upgrade root, stop after importing the new files, check the old app is still installed, resume and reopen the same character. Verify the installed version, app signature, executable, game paths and retained packs. Save explicitly on a disposable copy in the new game, quit and reopen. Check both gold balances, shared stash and settings. Game saves may legitimately change bytes when playing.
- Interrupt repair on the disposable install. Check process and lock cleanup, repeat repair, then check both directions of Previous Version using copies of the **pre-update** save. Verify app movement and a separate volume. Test physical media removal separately if claiming support for it.
- For a local ad-hoc feed, close the installed launcher and run the previous launcher built ad hoc from its tag. Check restart, retained previous launcher, wrong checksum and invalid signature.

```sh
DM_ROOT="$QA" python3 dm/verify/launcher_selfupdate.py \
  --feed "file://$NEW/manifest.json" --from-launcher "$OLD_ADHOC_APP" --keep
```

## Decide whether to release

Any failure in eligibility, installation, recovery, save integrity or the required gates blocks release. A private pass covers only those artifacts. Repeat the package and signing-team checks on the exact approved distribution build. Review the [draft notes](mac-1.0.35-draft.md) in both the launcher and the release page. Keep the required game version and the recovery warning outside the three sections the launcher strips. Follow the [roadmap decision](../ROADMAP.md#release-decision).
