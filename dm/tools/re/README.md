# dm/tools/re: the engine-analysis database

A private, persistent Ghidra database of the game's `main` program, so that fixes can rest on what the engine actually does. Sessions and people query it through a local server; the names it collects flow back into the repo's debugging tools.

**Everything it produces stays on your machine, in `$DM_ROOT/re` (default `~/dm-work/re`).** Decompiled code, disassembly, string dumps and Ghidra files never go into this repository, an issue, a pull request or a web page (CONTRIBUTING rule 1, [docs/DERIVED.md](../../../docs/DERIVED.md)). What may enter the repo is what already does: addresses with descriptions in our own words, and original tool code like this folder. The local `pre-commit` guard refuses disassembler databases and staged lines that look like decompiler output. `$DM_ROOT/re` is outside the checkout. Exports stay out of Git. Setup leaves any earlier local history intact.

## Requirements

- Ghidra 12.2 (`brew install ghidra`, then `brew pin ghidra`: an upgrade converts projects one way) and Java 25 (`brew install openjdk@25`).
- Python 3.13 and `uv`. Setup installs the PyGhidra wheel and type stubs from the selected Ghidra distribution into `$DM_ROOT/re/venv`. JPype1 is pinned to 1.5.2 because 1.8.1 produced Java property initialization errors with PyGhidra 3.2.0 in a working decompilation. The installed versions are recorded in `re/log/toolchain.txt`.
- The extracted game files (`./setup.sh`), about 3 GB of disk for the project, and memory: run one Ghidra process at a time, not next to a game run or an Xcode build.

## Check the installation without game data

Use an absolute `DM_ROOT` outside the checkout. Use the same directory for each command. The default is `~/dm-work`. Setup creates new private directories with owner-only access. Set `GHIDRA_INSTALL_DIR` to the distribution containing `Ghidra/application.properties` and `JAVA_HOME` to the JDK if the Homebrew defaults do not apply.

```bash
dm/tools/re/re.sh setup
dm/tools/re/re.sh doctor
dm/verify/dev.sh analysis
dm/tools/re/re.sh status
```

Doctor reports tool versions and distinguishes installation health from the presence of a project or export. The Ghidra self-test compiles a separate ARM64 arithmetic function, imports and analyzes it, checks decompiler output, writes a comment, reopens the project, then packs and restores it with a note. The temporary data stays under `re/log` and is removed after the test. No game project is opened or query server started. The test has a three-minute timeout. Commands needing an absent game database exit 3. Keep Ghidra pinned until a copy has passed a migration test.

For focused Python checks, use `pyright --project dm/tools/re --pythonpath "${DM_ROOT:-$HOME/dm-work}/re/venv/bin/python" dm/tools/re/checkpoint.py dm/tools/re/toolcheck.py dm/tools/re/test_checkpoint.py`. Ghidra provides Python type stubs for Java modules loaded at runtime. Pyright can report missing Python source for these modules. Confirm runtime behavior with the self-test.

## Building the database (once)

```bash
dm/tools/re/re.sh convert     # ExeFS main → re/in/main.elf (nso2elf.py)
dm/tools/re/re.sh import      # into the project; a function at each .eh_frame start; non-returning imports
dm/tools/re/re.sh check       # relocations, relocated bytes, text bytes, eh_frame functions → CHECK OK
dm/tools/re/re.sh analyze     # Ghidra auto-analysis incl. Decompiler Parameter ID (long: run in the background)
dm/tools/re/re.sh baseline    # decompile every function once → log/decomp_baseline.json
dm/tools/re/re.sh reflect     # the engine's own class / field / enum registrations → export/reflect.json (reflect.py)
dm/tools/re/re.sh tables      # the data tables' columns and where each table hangs → export/tables.json (tables.py; runs the game: server stopped)
dm/tools/re/re.sh autoname    # bulk naming candidates → $DM_ROOT/re/names_auto.tsv (autoname.py; prints coverage)
dm/tools/re/re.sh seed        # what the repo already knows, plus the reflection and data tables and the bulk names (below)
dm/tools/re/re.sh export      # names and types as private files
dm/tools/re/re.sh snap        # checkpoint the program and private research
```

- `nso2elf.py` turns the NSO into a standard ELF shared object, so Ghidra's own ELF loader applies all 63,284 relocations and names the 656 imports. It adds section headers (Ghidra only analyses unwind tables in blocks named `.eh_frame*` and only treats `.got*` as read-only). No byte is changed.
- **Addresses.** The program sits at base `0x7100000000`, so the low 32 bits of a project address are the `main+0x…` offset: a function Ghidra calls `FUN_71…` followed by `005d3bc0` is `main+0x5d3bc0`. Tools take and print `main+0x…`.

## Preserve and verify the research

Stop the query server and close the Ghidra window before taking a snapshot. Finish any writes to the notes or exports first. Run `dm/tools/re/re.sh snap` after important annotations and before changing tool versions or game builds. Each new directory under `re/snap/main-<UTC timestamp>` contains the packed program, available notes, curated names, enums, exports, selected analysis records and a SHA-256 manifest. Only the completed directory is published. Older copies stay in place. Watch disk usage.

```bash
# Set SNAP to the directory printed by the snapshot command.
dm/tools/re/re.sh verify-snap "$SNAP"
dm/tools/re/re.sh restore-copy "$SNAP"
```

Verification checks the files against the manifest. Use trusted private snapshots only. Restore creates a new workspace under `re/recovered/copy-…`, leaving the active project alone. Open its `re/ghidra/d2r.gpr` to check representative comments, names and types. Earlier standalone GZF files can still be opened in a separate Ghidra project. They lack the new sidecar files and manifest.

Snapshots contain private program data. Keep an independent copy of the complete verified directory on private encrypted storage. A snapshot on the same disk cannot cover loss of that disk or workspace. The environment, original inputs, live traces, reference files and other projects are outside the snapshot. Preserve those separately as needed.

## Engine fidelity workflow

Keep each game build in a separate workspace. Record the build ID, export profile, host revision, question and observable expectation in a private note. Distinguish static observations, inferences, measured behavior and conflicting evidence. Never carry offsets or confidence across builds without checking them again.

For rendering, start with a single scene and record the expected frame ordering or state transition. For audio, isolate buffer order, channel routing and callbacks from the listening test. For save or lifecycle behavior, use disposable copies and check the round trip. Turn the finding into a minimal synthetic test on the host side, change one behavior and rerun the test. Verify against the matching game build when available. Update the engine change register with a description in your own words and the test result. Keep private code, traces and annotations out of the register.

## Querying it

Only one process can open the project at a time. The query server is that process while it runs; every other command refuses to start until `re.sh stop`.

```bash
dm/tools/re/re.sh serve       # pyghidra-mcp on 127.0.0.1:8000 (serve.py: no full index at startup; --index for one)
dm/tools/re/re.sh q decompile main+0x5d3bc0 [--callees --xrefs --strings]
dm/tools/re/re.sh q xrefs main+0x2f05458
dm/tools/re/re.sh q callgraph main+0xb1dc60 [--called]
dm/tools/re/re.sh q strings PanelManager      # also: find <name>, bytes <addr> [n]
dm/tools/re/re.sh q name main+0x… NewName     # rename a function (saved)
dm/tools/re/re.sh q comment main+0x… "what it does"
dm/tools/re/re.sh stop        # SIGINT: the server saves, then closes the project
```

`DM_RE_PORT` moves the server and the client off port 8000.

`xrefs`, `strings` and `find` end with a `Searched:` line: the query, its limit, the export date, the count, and whether the list was cut at `--limit`. `xrefs` lists direct references only (calls through vtables, message dispatch or computed branches don't show). `strings` searches only the strings the analysis defined, not every byte sequence in the program. A negative claim in a note quotes that line; 0 results means none within that scope.

```bash
dm/tools/re/re.sh addrcheck   # every main+0x… the sources cite lands in a known function or name (addrcheck.py; last line READDR OK|RED)
```

Prefer `re.sh q` for one-off queries. Keep any optional MCP connection local and limited to one checkout.

## The live snapshot

Live runs (the hooks of `dm/host/dm_live.c`; `dm/verify/debugging.md` "Live hooks") and their reports read a snapshot of the map, so they work whether or not the project is open:

```bash
dm/tools/re/re.sh live-index                 # $DM_ROOT/re/live/index.sqlite (server stopped): about 7 s for the image part, then the map part
dm/tools/re/re.sh live-decomp main+0x…       # one function's decompiled text with each line's instruction addresses → re/live/decomp/<offset>.json
python3 dm/tools/re/live_index.py stats      # row counts and what built it
```

- **From the product's rewritten image** (`live_index.py image`, the project venv's capstone): every basic block's first instruction (`blocks`), every call site with its target or marked computed (`calls`), the addresses the rewriter changed, which hooks leave alone (`never_hook`, from the product's gates, cuts, observation gates, parameters, switches and register sites), and the export's names (`names`).
- **From the project** (`live_index.py ghidra`): every function with its size and prototype, each parameter's name, type and register (`functions`, `params`), and the `/dm` structures and enums with their fields (`structs`, `fields`, `enums`).
- `meta` records the product and when each part was built; rebuild after `re.sh seed` or a product change.

## Live runs: the run store, reports, the write-back and the MCP server

A live run is a folder of `$DM_ROOT/re/live/runs/<time>_<name>/` holding everything one run of the game with the hooks on produced (`run.json`: the host commit, the product and whether the snapshot matches it; the scenario; the records, the census, the coverage files; `summary.json`). Commands take a run's name, `latest` or nothing.

```bash
python3 dm/tools/re/live.py run <scenario.scn> [--name N]     # headless CLI host with DM_LIVE=1 into a new run, then the report
python3 dm/tools/re/live.py report [run]                      # hooks with typed arguments and callers, watchpoint writers, census, coverage, edges
python3 dm/tools/re/live.py table [run]                       # one line per hook: hits per phase (each counts*.tsv), records, threads, callers, values
python3 dm/tools/re/live.py edges [run]                       # computed call sites resolved by the recorded callers → edges.tsv
python3 dm/tools/re/live.py propose [run] a.tsv b.tsv --label walking   # functions that ran only in b → re/live/proposals.tsv (leads for review)
python3 dm/tools/re/live.py view [run] main+0x…               # decompiled lines with coverage, hits and values → re/live/view/<run>/<offset>.html
dm/tools/re/re.sh ingest [run] [--dry-run]                    # the findings into the project (server stopped)
dm/tools/re/re.sh ingest [run] --unknown u-…-NN --resolution "what the run showed" [--status contradicted]
```

- **Typed values.** A hook on a function's first instruction lists the function's register arguments from the snapshot with their most frequent values. Most prototypes in the map are still the analysis's guesses, so say what a register points at in the hook itself: `type=x0:Unit` (the engine ignores it) makes `cap=[x0+0x4].w` read as `Unit.class_id`.
- **Edges.** A recorded call whose return address follows a call through a register names that site's target (a job runner reaching its jobs, a vtable call reaching its method). Record callers with `live.py trace-spec --records N` over a range.
- **The view** is a local file with decompiled text: it stays on this machine. It needs the function's decompile cache, built on demand when the query server is stopped.
- **`re.sh ingest`** writes a `[live: <run>]` comment on each function a hook recorded (for a feature map run: `runs during: <tag>` on each tagged function), a computed-call reference for each resolved edge (so `q xrefs` and call graphs show it) and a `dm-live` bookmark on each function coverage saw run. It names and types nothing: names stay a person's decision. With `--unknown` it also closes a row of the unknowns ledger with a `[probed: <run>, <product>]` resolution and runs `unknowns.py check`. It refuses a run made on another product than the snapshot's.
- **More reports** (`dm/verify/debugging.md` "Live hooks" says how each is recorded): `live.py cost [run]` (instructions and cycles per call for `cost=1` hooks, and their on / off difference when `ab=1` hooks alternated), `ab [run]` (a `DM_NVN_UB` run's paired differences), `draws [run] [--by …] [--hook H]` (the tagged-draw log: which call, and with `tag=set` which item, asked for each draw; shader keys named from `dm/gfx/nvn/shader_map.tsv`, tag values from the run's name tables: the control port's `names` dump and `nameof=` hooks), `writes [run] --tick N` (watch records by game tick), `dump --tick A-B`, and `replay <recording> --hooks F` (a recorded session replayed with new hooks and watches armed from the start; the ticks are compared with the recording).
- **The feature map** (`featuremap.py`): `run <plan>` drives a headless game through the plan's actions with block coverage (every block that ran is trapped again before each action) and writes `features.tsv` in the run: each function that ran only during actions, the actions it ran in, a tag (`ui/inventory`, `area/* (6)`, `a+b`, `shared: area x13, combat x2`) and whether any block of it runs while idle (`new`). A plan is text: `save`, `env`, `setup` and its steps, then `action <label>` blocks of scenario steps; a label starting with `idle` is one more baseline window. `report [run]` prints each action's own functions, `merge [run]` adds the run to `$DM_ROOT/re/live/features.tsv`. A tag says when code runs; it is evidence for a name, never a name. `featuremap_basic.plan` is a first plan made of public scenario steps and `featuremap_wide.plan` a wider one (41 windows, 4 minutes); `re.sh ingest <run>` on a feature-map run wrote 5,824 function comments in 5 s.
- **`live_mcp.py`** exposes the reports to an MCP client, plus a game kept alive between calls: `game_start` / `game_step` (one scenario line: `live do=add …`, `stick 0 1 frames=60`, `state`) / `game_stop`, `run_scenario`, `lookup`, `struct`, `report`, `counts`, `cover`, `cover_diff`, `cost`, `draws`, `writes`, `replay`, `feature_map`, `edges`, `view`, `ingest`. The optional stdio command from the main checkout is `"$DM_ROOT/re/venv/bin/python" -I "$PWD/dm/tools/re/live_mcp.py"`.

## What `seed` writes

All of it is re-runnable; hand-given names (Ghidra's `USER_DEFINED`) are never overwritten.

- Every NVN function-pointer slot from `dm/gfx/nvn/nvn_slots.tsv` as `pfn_<name>`, typed from `nvn.h` when it parses.
- Every source comment that mentions `main+0x…`, as a `[dm]` pre-comment at that address.
- The rewrite rules (`main.cuts/obs/params.tsv` of the build output) as `dm-rewrite` bookmarks.
- The widget vtables of `dm/host/dm_widget.h` as `vt_<Class>`, and structures under `/dm`: the widget base and per-class fields, the unit → path → room → level chain (`dm_unit.h`, `dm/verify/tick_state_format.md`), and the game object with its five unit hash tables, the inventory and the item data (the reading notes in `dm/host/diag.c`).
- The curated name table `$DM_ROOT/re/names.tsv`: `offset<TAB>name<TAB>confidence<TAB>source`, one row per name, `#` for comments. Confidence is `high`, `medium` or `low`. It wins over every other source.
- The engine's reflection tables from `reflect.py`. The game registers its UI and data classes with their parent class and a table of fields (the names layout JSON uses, with byte offsets); `reflect.py` runs each registration in a CPU emulator (Unicorn, project venv) and reads the tables back. `seed` turns them into one structure per class under `/dm/reflect` (parent fields included), `type_<Class>` descriptors, `vt_Type_<Class>`, `<Class>_Create` factories and `<Class>_GetType` getters, and makes the message channels and each channel's actions into enums under `/dm/enums` (values = the FNV-1a 64 hashes the game compares against). Enums whose values the game builds in code go in `$DM_ROOT/re/enums.tsv` (`enum<TAB>name<TAB>value<TAB>source`).
- The data tables from `tables.py`. At startup the game reads each excel table into an array of fixed-size records, driven by a column array on the reader's caller's stack: 0x20-byte entries of name, kind, length or bit number, offset in the record, and a link or callback. Those arrays exist only during the call, so `tables.py` takes them from the running game: lldb starts the headless CLI host, breaks at the table reader (`main+0x4d9040`) to copy the whole column array, at its allocation point (`main+0x4d96b0`) for the record array and row count, and when the master loader returns (`main+0x2410e0`) looks for each record array in the three table root objects (`[main+0x2d64a28/a38/a48]`). The game reads every table twice, once per data version (loader flags 2 and 3). `seed` turns this into one record structure per table under `/dm/tables` (`txt_<table>`, fields named after the columns, flag bits merged into one `u32` whose comment lists the bits, lookups commented with the table they look up), a `DataTables` structure for the root objects (each table's record pointer and row count, plus the merged item table at `+0x15c0`) and the three root pointers (`[main+0x2d64a18 + version × 16]`, data versions 1–3 as in `G+0x106` and unit `+0x1bd`; version 1 shares version 2's root) as typed `g_tables_v1..v3`. About a minute; it refuses while the query server is up.

- The bulk naming candidates `$DM_ROOT/re/names_auto.tsv` from `autoname.py`, rows marked `high` or `medium` only, after `names.tsv` (its addresses and hand names are never touched). `autoname.py` derives names mechanically for functions still unnamed: a `Class::Method` string only that function references (`Class__Method`), a library source-file path in its asserts (`<library>_<file>_<offset>`), a whole function that is one branch to a named one (`j_<name>`), a slot only one known vtable references (`<Class>_vf<slot>`, from `vt_<Class>` labels, the C++ type info that library code keeps, and the vtable each reflected class's factory stores; game code has no type info, and a factory that takes several vtables is only listed as `low`), a data-table callback (`TxtCb_<table>_<column>`), and the client command packet handlers read one by one (`$DM_ROOT/re/notes/c2s_labels.tsv`). Short wrappers around one named function are listed as `low` for review and not written. Review the file before `seed`; it prints naming coverage before and after.

## Where the names go

`export` writes `$DM_ROOT/re/export/main.names.tsv` (offset, name, kind, confidence, source, evidence), `types.h` and `profile.json`. Source is `manual`, `seed`, `auto:<rule>` (bulk names, which keep their own confidence; `auto:dropped` = a bulk name whose row is gone, exported as low) or `analysis`. Evidence is `names.tsv`'s optional fifth column (static, derived, probed, observed-mac, observed-iphone); otherwise `derived` for names our tooling computed (reflection, data tables, bulk rules, known from seed's ledger `log/seed_names.tsv`) and `static` for the rest (code readings, the loader's symbols, NVN slots, widget vtables).

Each step stamps what it used as it runs (`log/stamps.json`): `import` the game binary, `main.elf`, the build ID and the converter; `analyze` the Ghidra version and analysis options; `seed` names.tsv, names_auto.tsv, enums.tsv, reflect.json, tables.json; `reflect`, `tables` and `autoname` their own script. `export` writes those stamps into `profile.json`, and `re.sh profile` compares them with the files and tools now and names what to rerun. A key no step has stamped yet is recorded as it was at export and listed as unstamped. The import check and decompile baseline summaries are recorded beside, not compared.

## Files

| File | What it does |
|---|---|
| `re.sh` | Entry point: environment, project lock, server start / stop |
| `nso2elf.py`, `test_nso2elf.py` | NSO → ELF; unit test on a hand-built NSO (no game files) |
| `ghidra_db.py` | `import`, `analyze`, `baseline`, `check` |
| `reflect.py` | Extracts the engine's reflection registrations (classes, fields, enums) by emulation |
| `tables.py` | Records the data tables' column arrays and record arrays from the running game (lldb) |
| `autoname.py` | Bulk naming candidates from strings, thunks, vtables, table callbacks and packet handlers |
| `seed.py` | Writes the repo's knowledge, the reflection and data tables and the accepted bulk names into the project |
| `export.py` | Names and types as private text files |
| `checkpoint.py` | Verified snapshots and recovery into separate projects |
| `toolcheck.py` | Toolchain diagnostics and offline ARM64 self-test |
| `serve.py` | Starts pyghidra-mcp without the startup index |
| `q.py` | Command-line client of the server |
| `dbprofile.py`, `test_dbprofile.py` | The database profile: what produced the export and what changed since (`re.sh profile`); unit test on synthetic files |
| `test_export.py` | Unit test of the export's provenance rules (curated, bulk, seeded and analysis names) |
| `addrcheck.py`, `test_addrcheck.py` | Checks the `main+0x…` addresses cited in the sources against the game's function table and the export; unit test on synthetic data |
| `live_index.py`, `test_live_index.py` | The live snapshot (`re.sh live-index`, `live-decomp`): blocks, call sites and rewritten addresses from the product's image; functions, prototypes and `/dm` types from the project; the decompile cache. Unit test on synthetic data |
| `ingest.py` | Writes a live run's findings into the project (`re.sh ingest`): comments, computed-call references, coverage bookmarks, the unknowns ledger |
| `live_mcp.py` | The MCP server `dm-live`: the reports and a game kept alive between calls, for an MCP client |
| `featuremap.py` | The map of code by feature: a plan of actions driven on a headless game with block coverage; `run`, `report`, `merge` (`featuremap_basic.plan` is a first plan) |
| `test_featuremap.py` | Unit test of the plan parser, the tags and the per-action sets on synthetic coverage files |
| `test_live.py` | Unit test of the report and write-back logic on synthetic records and a hand-built snapshot |
| `live.py` | Reads the live hooks' output (`dm/host/dm_live.c`, `DM_LIVE=1`; `dm/verify/debugging.md` "Live hooks"): `summary` per hook and watchpoint (records, threads, rate, callers named through `guestsyms.py`, return durations, capture values, writers) and `dump`; `blocks` and `trace-spec` write the block list for coverage and the per-function list for the call-trace mode; `counts`, `cover` and `cover-diff` report them. Its output names game functions: it stays in the run folder or under `$DM_ROOT/re` |
