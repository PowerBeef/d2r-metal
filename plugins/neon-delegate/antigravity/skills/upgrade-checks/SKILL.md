---
name: upgrade-checks
description: Prepare forward-only Mac update and installer compatibility tests.
---
The public baseline is v2.1.0 with 1.0.34.0. Target only 1.0.35.0 on the new Mac candidate. Confirm identity across the host, resource validation, installer, launcher, product and docs. Exercise invalid input and interruptions before replacing an install. Test clean installs and upgrades using disposable copies. Verify characters, saves, stash, gold and settings after restart. Preserve recovery. Never weaken signatures or integrity checks. Check the exact tested commit before distribution. Signing and release actions require separate human approval.
