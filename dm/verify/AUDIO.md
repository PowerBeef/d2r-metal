# Audio verification

Use separate runs for callback timing, captured samples and listening. A successful device open alone cannot establish any of these.

## Independent checks

Run `dm/verify/dev.sh audio` after bootstrap. It tests synthetic PCM, signed saturation and 5.1 channel routing, the 100,000-buffer queue both normally and under ThreadSanitizer, and a silent CoreAudio playback interrupted by suspension. The nine-channel rejection is an intentional negative test. The last line of callbacks.log reports real callback counts before suspension and after resume. A real output must advance in both phases.

A missing AudioUnit leaves queue testing possible. The ordinary host suite reports that limitation with ⚪ so its unavailable count stays visible. The dedicated command requires output and returns 3 on fallback. A failed resume after real playback is red. If sandboxed, retry with hardware access and inspect the chosen route. This test sends zeros and never changes system volume.

## With a prepared workspace

Run `dm/verify/dev.sh mac-status` to check the active Mac profile. It supplies a disposable Warlock fixture. For a checkout without a local profile, build the current host and prepare the scenario's warlock fixture as described in [scenarios](scenarios/README.md). Both following commands take the Mac lock via the scenario runner, open the CLI host in front and enable real sound.

- `dm/verify/dev.sh game-audio` waits for loading, allows three seconds to settle and checks a ten-second interval. The real callback count must increase and cumulative underruns must stay unchanged. Inspect the state replies and steps.tsv in the scenario run. For movement complaints, repeat on a movement route with the same counter checks bracketing the problem segment.
- `dm/verify/dev.sh capture` uses the active profile's audio scene and writes to a fresh directory under `$DM_ROOT/run/audio`. The profile checks at least ten seconds, both stereo channels, no rail hits and exact mixing with a maximum queued tail of 8,192 input frames. Keep the two PCM files and the QC log private. An unconfigured checkout uses the town loop and checks a second of stereo output. Inspect the channel count in the host log. A six-channel input has front left, front right, centre, LFE, rear left and rear right. The host omits LFE in its stereo mix.

`DM_AUDIO_DUMP` records only accepted buffers. `DM_AUDIO_OUT_DUMP` records samples passed to CoreAudio after mixing. Each enabled tap copies whole blocks into a 1 MiB ring. A background thread writes both files. Graceful shutdown seals the rings and waits for the last copy and file close before exiting. A failure to open, overflow, write error, partial frame or interrupted run invalidates the capture. Match the final `audio_capture` byte counts in the host log to the files. Keep both taps disabled for benchmark and underrun evidence.

## Offline analysis

Use the activated project environment or the isolated test interpreter. Substitute the private capture directory for RUN.

```bash
artifacts/ci-venv/bin/python dm/tools/audio_qc.py "$RUN/input.pcm" --channels 6
artifacts/ci-venv/bin/python dm/tools/audio_qc.py "$RUN/output.pcm" --min-seconds 1
```

For aligned 5.1 and stereo taps from the same completed run, check the exact signed Q15 downmix.

```bash
artifacts/ci-venv/bin/python dm/tools/audio_qc.py "$RUN/output.pcm" --min-seconds 1 \
  --mix-input-51 "$RUN/input.pcm"
```

The comparison starts at frame zero, checks both channels of every output frame and reports the first differing frame, counting from zero. It allows no surplus input by default. If the test permits audio still queued at shutdown, set an explicit budget with `--max-queued-frames N`. The report counts that tail separately. Check tap alignment and underruns before attributing a mismatch to the mixer. The tool never trims leading silence or shifts samples to find a match.

Input is headerless signed PCM16 little-endian, interleaved at 48 kHz. The RESULT JSON reports frame count, duration, per-channel absolute peak in PCM units, RMS dBFS (null for silence), DC as a fraction of full scale, exact rail counts and the longest all-zero interval across all channels. Exit 0 means checks passed, 1 indicates silence, a dead stereo channel or an exceeded limit, and 2 indicates input or usage errors. Use `--max-zero-ms` and `--max-rail-samples` only after measuring comparable known-good material. Quiet passages can be intentional and a rail hit alone cannot prove audible clipping. A stereo check assumes both channels should carry sound.

For listening QC, compare the same scene and output route at unchanged volume. Check dialogue in the centre, left/right cues, effects during movement, music transitions and recovery after interruption or a route change. Record hardware, route, timestamp, revision, symptom and repeatability privately. Recheck on iOS with [the device workflow](../ios/README.md). PCM taps cannot establish physical playback or perceptual quality.
