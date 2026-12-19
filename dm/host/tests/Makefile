DM_ROOT ?= $(HOME)/dm-work
# dm/host 单测一条命令：make -C dm/host/tests run（秒级；产物放 build/ 不进仓）
# dm/host unit tests in one command: make -C dm/host/tests run (takes seconds; build output goes to build/ and is not committed)
PY ?= $(DM_ROOT)/build/cache/dm/venv/bin/python
EXEFS ?= $(DM_ROOT)/data/switch/3.4.95035/Update/ExeFS
B = build
MOVIE_PACKAGES = libavformat libavcodec libavutil libswscale
MOVIE_TEST_FLAGS ?= -O1
.PHONY: movie-real
# 依赖一行一个、按字母序（同 ../Makefile 的 SRC：免得加一个测试就整行冲突）；下面各条命令的先后不变
# Dependencies one per line in alphabetical order (same as SRC in ../Makefile: so that adding one test does not conflict on the whole line); the order of the commands below is unchanged
.PHONY: run archive-run
run archive-run: \
	$(B)/main.orig.bin \
	$(B)/subsdk0.orig.bin \
	$(B)/t_aim_cone \
	$(B)/t_altstack \
	$(B)/t_audio \
	$(B)/t_audio_spsc \
	$(B)/t_cloudmerge \
	$(B)/t_cloudsync \
	$(B)/t_condvar \
	$(B)/t_condvar_old \
	$(B)/t_custom \
	$(B)/t_dump \
	$(B)/t_dump_asan \
	$(B)/t_fs \
	$(B)/t_fs_case \
	$(B)/t_guest_clock \
	$(B)/t_hid_receipt \
	$(B)/t_kbm \
	$(B)/t_live \
	$(B)/t_hid_script \
	$(B)/t_hud_dead \
	$(B)/t_i18n \
	$(B)/t_minimap_lift \
	$(B)/t_loader_layout \
	$(B)/t_loader_reloc \
	$(B)/t_loader_weak \
	$(B)/t_mac_overlay \
	$(B)/t_app_mac \
	$(B)/t_modetx \
	$(B)/t_movie \
	$(B)/t_movie_loop \
	$(B)/t_bootlist \
	$(B)/t_namegen \
	$(B)/t_oe \
	$(B)/t_padmap \
	$(B)/t_picios \
	$(B)/t_picrec \
	$(B)/t_ctl \
	$(B)/t_events \
	$(B)/t_interaction_diag \
	$(B)/t_map_diag \
	$(B)/t_map_guard \
	$(B)/t_legend \
	$(B)/t_romfs_validate \
	$(B)/t_save_hooks \
	$(B)/t_scrub \
	$(B)/t_screen_mac \
	$(B)/t_geom \
	$(B)/t_svc_mem \
	$(B)/t_swkbd \
	$(B)/t_target_rank \
	$(B)/t_tables \
	$(B)/t_textbox \
	$(B)/t_thr_sem \
	$(B)/t_thread_leak \
	$(B)/t_touch \
	$(B)/t_touch_mac \
	$(B)/t_ui_taps \
	$(B)/t_unimpl \
	$(B)/t_unit_level \
	$(B)/t_video \
	$(B)/t_video_phone \
	$(B)/t_mv_restore \
	$(B)/t_widget
	python3 native_write_scan.py --selftest ..
	python3 widget_cache_scan.py --selftest ..
	python3 mode_scan.py ../..
	python3 ../../ios/tools/dm_i18n.py --check
	python3 ../../i18n/scan_literals.py
	$(B)/t_thread_leak
	$(B)/t_loader_weak
	$(B)/t_loader_reloc 2>/dev/null
	TMPDIR="$(abspath $(B))" $(B)/t_loader_layout
	$(B)/t_mac_overlay
	TMPDIR="$(abspath $(B))" $(B)/t_app_mac
	$(PY) test_mac_features.py
	python3 ../../tools/test_dmtest.py
	python3 ../../tools/test_dmevents.py
	python3 ../../tools/test_dmctl.py
	python3 ../../tools/test_scenario_bg.py
	python3 ../../tools/test_scenario.py
	python3 ../../tools/test_scenario_schemes.py
	python3 ../../tools/test_imgdiff.py
	python3 ../../tools/test_audio_qc.py
	python3 ../../tools/test_check_update.py
	python3 ../../tools/test_bench.py
	python3 ../../tools/test_bench_why.py
	python3 ../../tools/test_workspace_prune.py
	python3 ../../tools/test_picture.py
	python3 ../../tools/test_boothist.py
	python3 ../../tools/test_pso_seed.py
	python3 ../../tools/test_guestsyms.py
	python3 ../../tools/re/test_nso2elf.py
	python3 ../../tools/re/test_addrcheck.py
	python3 ../../tools/re/test_export.py
	python3 ../../tools/re/test_dbprofile.py
	python3 ../../tools/re/test_checkpoint.py
	python3 ../../tools/re/test_live_index.py
	python3 ../../tools/re/test_live.py
	python3 ../../tools/re/test_featuremap.py
	python3 ../../tools/test_quiet.py
	$(PY) ../../tools/test_nso_fnmap.py
	$(PY) ../../tools/test_fuzz_corpus.py
	python3 ../../verify/test_d2save.py
	python3 ../../verify/test_golden.py
	$(PY) ../../verify/test_motion_scan.py
	python3 ../../tools/test_tickdiff.py
	python3 ../../tools/test_explore.py
	python3 ../../tools/test_playbot.py
	python3 ../../tools/test_c2s.py
	python3 ../../tools/scenario.py check ../../verify/bench/*.scn
	python3 ../../verify/test_assertlib.py
	python3 ../../verify/touchcases/test_lib.py
	python3 ../../tools/scenario.py check ../../verify/scenarios/*.scn ../../verify/scenarios/saves/*.scn ../../verify/scenarios/faults/*.scn ../../verify/scenarios/manual/*.scn ../../verify/scenarios/heap/*.scn ../../verify/scenarios/picture/*.scn ../../verify/golden/*.scn
	$(if $(wildcard ../../verify/scenarios/pending/*.scn),python3 ../../tools/scenario.py check $(wildcard ../../verify/scenarios/pending/*.scn))
	python3 ../../tools/test_switches.py
	python3 ../../tools/test_enginemap.py
	python3 ../../tools/test_arrdump.py
# The archive runner separately checks the identical Git selector in its source checkout.
ifeq ($(MAKECMDGOALS),archive-run)
	@test -n "$(QA_WORKER)" && test -n "$(QA_MANIFEST)"
	"$(PY)" -I -B "$(QA_WORKER)/verify_switches.py" "$(abspath ../../..)" "$(QA_MANIFEST)"
else
	python3 ../../tools/test_gate_pick.py
	python3 ../../tools/switches.py check
endif
	$(B)/t_ctl
	python3 test_ctl_transport.py
	$(B)/t_events
	$(B)/t_interaction_diag
	$(B)/t_map_diag
	$(B)/t_map_guard
	$(B)/t_legend
	TMPDIR="$(abspath $(B))" $(B)/t_tables 2>/dev/null
	$(B)/t_textbox
	$(B)/t_touch
	$(B)/t_hid_script 2>/dev/null
	$(B)/t_hid_receipt 2>/dev/null
	$(B)/t_kbm
	TMPDIR="$(abspath $(B))" $(B)/t_live
	$(B)/t_touch_mac
	$(B)/t_oe 2>/dev/null
	$(B)/t_fs 2>/dev/null
	TMPDIR="$(abspath $(B))" $(B)/t_fs_case 2>/dev/null
	TMPDIR="$(abspath $(B))" $(B)/t_save_hooks 2>/dev/null
	DM_ROMFS="$(DM_ROOT)/data/switch/3.4.95035/Update/RomFS" $(B)/t_romfs_validate
	$(B)/t_audio
	$(B)/t_audio_spsc
	$(B)/t_swkbd
	$(B)/t_aim_cone
	$(B)/t_altstack
	$(B)/t_movie
	$(B)/t_movie_loop
	$(B)/t_condvar
	$(B)/t_condvar_old
	$(B)/t_dump 2>/dev/null
	ASAN_OPTIONS=detect_leaks=0 $(B)/t_dump_asan uaf 2>/dev/null
	$(B)/t_svc_mem
	$(B)/t_thr_sem
	$(B)/t_guest_clock
	$(B)/t_unimpl
	$(B)/t_target_rank 2>/dev/null
	$(B)/t_hud_dead
	$(B)/t_namegen
	$(B)/t_bootlist
	$(B)/t_minimap_lift
	TMPDIR="$(abspath $(B))" $(B)/t_ui_taps
	$(B)/t_mv_restore
	$(B)/t_modetx
	$(B)/t_padmap
	$(B)/t_picios
	$(B)/t_picrec
	$(B)/t_unit_level
	$(B)/t_widget
	TMPDIR="$(abspath $(B))" $(B)/t_cloudsync 2>/dev/null
	TMPDIR="$(abspath $(B))" $(B)/t_cloudmerge 2>/dev/null
	TMPDIR="$(abspath $(B))" $(B)/t_scrub
	$(B)/t_screen_mac
	$(B)/t_geom
	TMPDIR="$(abspath $(B))" $(B)/t_video 2>/dev/null
	TMPDIR="$(abspath $(B))" $(B)/t_video_phone 2>/dev/null
	TMPDIR="$(abspath $(B))" $(B)/t_custom 2>/dev/null
	for m in en zh none sysen syses systw sysru sysko tags game; do TMPDIR="$(abspath $(B))" $(B)/t_i18n $$m || exit 1; done
	$(PY) movie_cut.py $(B)/main.orig.bin $(B)/subsdk0.orig.bin
	$(PY) oe_notify.py $(B)/main.orig.bin
$(B)/t_i18n: t_i18n.c ../dm_i18n.c ../dm_i18n.h ../dm_i18n_tab.h | $(B)
	clang -O1 -Wall -Werror -I.. -o $@ t_i18n.c ../dm_i18n.c
$(B)/t_mac_overlay: t_mac_overlay.m ../app_mac_overlay.h | $(B)
	clang -O1 -Wall -Werror -fobjc-arc -framework Foundation -o $@ t_mac_overlay.m
$(B)/t_app_mac: t_app_mac.m ../app_mac.m ../romfs_validate.c ../romfs_validate.h ../dm_i18n.c ../dm_i18n_tab.h | $(B)
	clang -O1 -Wall -Werror -fobjc-arc -I.. -Wl,-dead_strip -framework Cocoa -o $@ t_app_mac.m ../dm_i18n.c
$(B)/t_app_mac_tsan: t_app_mac.m ../app_mac.m ../romfs_validate.c ../romfs_validate.h ../dm_i18n.c ../dm_i18n_tab.h | $(B)
	clang -O1 -g -fsanitize=thread -Wall -Werror -fobjc-arc -I.. -Wl,-dead_strip -framework Cocoa -o $@ t_app_mac.m ../dm_i18n.c
$(B)/t_hud_dead: t_hud_dead.c ../dm_hud.h | $(B)
	clang -O1 -Wall -Werror -I.. -o $@ t_hud_dead.c
$(B)/t_textbox: t_textbox.c ../dm_textbox_core.c ../dm_textbox_core.h | $(B)
	clang -O1 -Wall -Werror -o $@ t_textbox.c ../dm_textbox_core.c
$(B)/t_scrub: t_scrub.c ../dm_scrub.c ../dm_scrub.h | $(B)
	clang -O1 -Wall -Werror -o $@ t_scrub.c ../dm_scrub.c
$(B)/t_screen_mac: t_screen_mac.c ../dm_screen_mac.c ../dm_screen_mac.h ../dm_uiscreen.h | $(B)
	clang -O1 -Wall -Werror -I.. -o $@ t_screen_mac.c ../dm_screen_mac.c -lm
$(B)/t_geom: t_geom.c ../dm_geom.h | $(B)
	clang -std=c11 -O1 -Wall -Wextra -Werror -pedantic -I.. -o $@ t_geom.c -lm
$(B)/t_picios: t_picios.c t_picios_devices.h ../dm_picios.c ../dm_picios.h | $(B)
	clang -O1 -Wall -Werror -I.. -o $@ t_picios.c ../dm_picios.c -lm

$(B)/t_picrec: t_picrec.c t_picrec_cases.h t_picrec_fg_cases.h t_picrec_rt_cases.h ../dm_picrec.c ../dm_picrec.h ../dm_s3lv.h \
              ../dm_geom.h ../dm_screen_mac.c ../dm_screen_mac.h ../../gfx/nvn/nvn_mfx_limits.h ../../gfx/nvn/nvn_pace.h | $(B)
	clang -O1 -Wall -Werror -I.. -o $@ t_picrec.c ../dm_picrec.c ../dm_screen_mac.c -lm
# the Mac build of dm_video.c (t_video.c includes dm_video.c; t_video_fe.c holds the front-end stubs: generic and front_mac.m on this M6)
$(B)/t_video: t_video.c t_video_fe.c ../dm_video.c ../dm_picios.h ../hle.h ../dm_renderer_layout.h ../dm.h | $(B)
	clang -O1 -Wall -Werror -Wno-unused-function -I.. -Wl,-dead_strip -o $@ t_video.c t_video_fe.c
# dm_custom.c: Frame Drops follows its default unless the player picked the other value (custom_v 2), the Extras key bright
$(B)/t_custom: t_custom.c ../dm_custom.c ../dm_custom.h ../hle.h ../dm.h | $(B)
	clang -O1 -Wall -Werror -Wno-unused-function -I.. -Wl,-dead_strip -o $@ t_custom.c ../dm_custom.c
# the phone build of dm_video.c (DM_PHONE=1 on the Mac; t_video_phone.c includes dm_video.c, the stubs mirror front_ios.m)
$(B)/t_video_phone: t_video_phone.c t_video_phone_stubs.c ../dm_video.c ../dm_picios.h ../hle.h ../dm_renderer_layout.h ../dm.h | $(B)
	clang -O1 -Wall -Werror -Wno-unused-function -DDM_PHONE=1 -I.. -Wl,-dead_strip -o $@ t_video_phone.c t_video_phone_stubs.c
$(B)/t_widget: t_widget.c ../dm_widget.h | $(B)
	clang -O1 -Wall -Werror -I.. -o $@ t_widget.c
$(B)/t_unit_level: t_unit_level.c ../dm_unit.h | $(B)
	clang -O1 -Wall -Werror -I.. -o $@ t_unit_level.c
$(B)/t_padmap: t_padmap.c ../dm_padmap.h ../dm_input.h | $(B)
	clang -O1 -Wall -Werror -o $@ t_padmap.c
$(B)/t_minimap_lift: t_minimap_lift.c ../dm_cursor.c ../dm_cursor.h | $(B)
	clang -O1 -Wall -Werror -Wno-unused-function -I.. -Wl,-dead_strip -o $@ t_minimap_lift.c
$(B)/t_ui_taps: t_ui_taps.c ../dm_cursor.c ../dm_cursor.h | $(B)
	clang -O1 -Wall -Werror -Wno-unused-function -I.. -Wl,-dead_strip -o $@ t_ui_taps.c
$(B)/t_mv_restore: t_mv_restore.c ../dm_cursor.c ../dm_cursor.h | $(B)
	clang -O1 -Wall -Werror -Wno-unused-function -I.. -Wl,-dead_strip -o $@ t_mv_restore.c
$(B)/t_modetx: t_modetx.c ../dm_modetx.h | $(B)
	clang -O1 -Wall -Werror -o $@ t_modetx.c
$(B)/t_bootlist: t_bootlist.c ../dm_bootlist.c ../hle.h ../dm.h | $(B)
	clang -O1 -Wall -Werror -Wno-unused-function -I.. -o $@ t_bootlist.c ../dm_bootlist.c
$(B)/t_namegen: t_namegen.c ../dm_namegen.c | $(B)
	clang -O1 -Wall -Werror -o $@ t_namegen.c ../dm_namegen.c
$(B)/t_cloudsync: t_cloudsync.c ../dm_cloudsync.c ../dm.h | $(B)
	clang -O1 -Wall -Werror -I.. -o $@ t_cloudsync.c ../dm_cloudsync.c
$(B)/t_cloudmerge: t_cloudmerge.c ../dm_cloudmerge.c ../dm_cloudsync.c ../dm_savebits.c ../hle.h ../dm.h | $(B)
	clang -O1 -Wall -Werror -Wno-unused-function -I.. -o $@ t_cloudmerge.c ../dm_cloudsync.c ../dm_savebits.c
$(B)/t_touch: t_touch.c ../hle_touch.c ../front.h ../dm.h | $(B)
	clang -O1 -Wno-unused-function -I.. -o $@ t_touch.c ../hle_touch.c
$(B)/t_fs: t_fs.c t_fs_stub.c ../hle_fs.c ../hle.h ../dm.h ../dm_i18n.c | $(B)
	clang -O1 -Wno-unused-function -I.. -o $@ t_fs.c t_fs_stub.c ../dm_i18n.c
$(B)/t_audio: t_audio.c ../hle_audio.c ../hle.h ../dm.h | $(B)
	clang -O1 -Wno-unused-function -I.. -o $@ t_audio.c -framework AudioToolbox -framework CoreAudio -framework CoreFoundation
# dm_tables.c alone (dm_table_read is inline in dm_tables.h): the table reader, the status text, the red marking in the Mac App
$(B)/t_tables: t_tables.c ../dm_tables.c ../dm.h ../dm_tables.h | $(B)
	clang -O1 -Wall -Werror -I.. -o $@ t_tables.c ../dm_tables.c
$(B)/t_audio_spsc: t_audio_spsc.c ../hle_audio.c ../hle.h ../dm.h | $(B)
	clang -O1 -Wno-unused-function -I.. -o $@ t_audio_spsc.c -framework AudioToolbox -framework CoreAudio -framework CoreFoundation
$(B)/t_audio_spsc_tsan: t_audio_spsc.c ../hle_audio.c ../hle.h ../dm.h | $(B)
	clang -O1 -g -O1 -fsanitize=thread -Wno-unused-function -I.. -o $@ t_audio_spsc.c -framework AudioToolbox -framework CoreAudio -framework CoreFoundation
$(B)/t_swkbd: t_swkbd.c ../hle_swkbd.c ../hle.h ../dm.h | $(B)
	clang -O1 -Wno-unused-function -I.. -o $@ t_swkbd.c ../hle_swkbd.c
$(B)/t_aim_cone: t_aim_cone.c ../hle_private_aim.c ../dm.h ../dm_input.h | $(B)
	clang -O1 -Wall -Werror -Wno-unused-function -I.. -Wl,-dead_strip -o $@ t_aim_cone.c
$(B)/t_movie_loop: t_movie_loop.c ../hle_movie.c ../hle.h ../dm.h | $(B)
	clang -O1 -Wall -Werror -Wno-unused-function -I.. -o $@ t_movie_loop.c
$(B)/t_movie: t_movie.c ../hle_movie.c ../hle.h ../dm.h | $(B)
	clang -O1 -Wno-unused-function -I.. -o $@ t_movie.c ../hle_movie.c
$(B)/t_movie_real: t_movie_real.c ../hle_movie.c ../dm_movie_decode.c ../dm_movie_decode.h ../hle.h ../dm.h | $(B)
	clang $(MOVIE_TEST_FLAGS) -Wall -Wno-unused-function -DDM_MOVIE_FFMPEG=1 -I.. -o $@ t_movie_real.c ../dm_movie_decode.c $(shell pkg-config --cflags --libs $(MOVIE_PACKAGES))
movie-real: $(B)/t_movie_real
	$(PY) movie_real.py $(B)/t_movie_real
$(B)/t_altstack: t_altstack.c t_altstack_stub.c ../crash.c ../dm.h | $(B)
	clang -O1 -Wno-unused-function -I.. -o $@ t_altstack.c t_altstack_stub.c ../crash.c
$(B)/%.orig.bin: $(EXEFS)/% | $(B)
	$(PY) ../../tools/nso.py $< $@ > /dev/null
$(B):
	mkdir -p $@
.PHONY: run tsan
tsan: $(B)/t_audio_spsc_tsan $(B)/t_svc_mem_tsan $(B)/t_app_mac_tsan
	$(B)/t_audio_spsc_tsan
	$(B)/t_svc_mem_tsan
	$(B)/t_svc_mem_tsan disjoint 300
	$(B)/t_svc_mem_tsan overlap 300
	TMPDIR="$(abspath $(B))" TSAN_OPTIONS=halt_on_error=1 $(B)/t_app_mac_tsan
$(B)/t_dump: t_dump.c ../hle_thread.c ../crash.c ../dm.h | $(B)
	clang -O1 -Wall -Wno-unused-function -I.. -o $@ t_dump.c ../crash.c
$(B)/t_dump_asan: t_dump.c ../hle_thread.c ../crash.c ../dm.h | $(B)
	clang -O1 -g -fsanitize=address -Wall -Wno-unused-function -I.. -o $@ t_dump.c ../crash.c
$(B)/t_thr_sem: t_thr_sem.c ../hle_thread.c ../dm.h | $(B)
	clang -O1 -g -fsanitize=undefined -fno-sanitize-recover=undefined -Wall -Wno-unused-function -I.. -o $@ t_thr_sem.c
$(B)/t_svc_mem: t_svc_mem.c ../hle_svc.c ../hle.h ../dm.h | $(B)
	clang -O1 -Wall -Wno-unused-function -I.. -o $@ t_svc_mem.c
$(B)/t_svc_mem_tsan: t_svc_mem.c ../hle_svc.c ../hle.h ../dm.h | $(B)
	clang -O1 -g -fsanitize=thread -Wall -Wno-unused-function -I.. -o $@ t_svc_mem.c
$(B)/t_condvar: t_condvar.c t_condvar_stub.c ../hle_thread.c ../dm.h | $(B)
	clang -O1 -Wno-unused-function -DDM_TEST_HOOKS -I.. -o $@ t_condvar.c t_condvar_stub.c ../hle_thread.c
$(B)/t_condvar_old: t_condvar.c t_condvar_stub.c ../hle_thread.c ../dm.h | $(B)
	clang -O1 -Wno-unused-function -DDM_TEST_HOOKS -DDM_TEST_CV_OLD_ORDER -I.. -o $@ t_condvar.c t_condvar_stub.c ../hle_thread.c

$(B)/t_fs_case: t_fs_case.c ../hle_fs.c ../hle.h ../dm.h ../dm_i18n.c | $(B)
	clang -O1 -Wno-unused-function -I.. -o $@ t_fs_case.c ../dm_i18n.c
# 存档钩子单测带 ASan + UBSan：三个模块各编一个目标文件（静态量互不冲突），驱动直接包含 hle_fs.c
# The save hook unit test is built with ASan + UBSan: one object file per module (their statics do not clash), and the driver includes hle_fs.c directly
SAVE_CF = -O1 -g -fno-omit-frame-pointer -fsanitize=address,undefined -Wno-unused-function -I..
$(B)/t_save_hooks: t_save_hooks.c t_save_stub.c ../hle_fs.c ../hle.h ../dm.h | $(B)
	clang $(SAVE_CF) -o $@ t_save_hooks.c t_save_stub.c
$(B)/t_romfs_validate: t_romfs_validate.c ../romfs_validate.c ../romfs_validate.h ../dm_i18n.c ../dm_i18n_tab.h | $(B)
	clang -O1 -Wno-unused-function -I.. -o $@ t_romfs_validate.c ../romfs_validate.c ../dm_i18n.c

$(B)/t_hid_script: t_hid_script.c t_touch_tick_stub.c ../hle_hid.c ../dm_cursor.c ../dm_hud.c ../dm_hud.h ../touch_mac.c ../../ios/Sources/dm_touch_controls.c ../hle.h ../dm.h ../dm_input.h ../front.h | $(B) ../dm_prof.c
	clang -O1 -Wno-unused-function -I.. -I../../ios/Sources -o $@ t_hid_script.c t_touch_tick_stub.c ../dm_cursor.c ../dm_hud.c ../touch_mac.c ../../ios/Sources/dm_touch_controls.c -lm ../dm_prof.c

$(B)/t_oe: t_oe.c t_oe_stub.c ../hle_oe.c ../dm_picios.h ../hle.h ../dm_renderer_layout.h ../dm.h ../dm_s3lv.h | $(B)
	clang -O1 -Wno-unused-function -I.. -o $@ t_oe.c t_oe_stub.c

$(B)/t_kbm: t_kbm.c ../dm_kbm.c ../dm_kbm.h
	clang -O1 -Wall -Werror -I.. -o $@ t_kbm.c
$(B)/t_live: t_live.c ../dm_live.c ../dm_live.h ../dm.h | $(B)
	clang -O1 -Wall -Werror -I.. -o $@ t_live.c
$(B)/t_hid_receipt: t_hid_receipt.c t_touch_tick_stub.c ../hle_hid.c ../dm_cursor.c ../dm_hud.c ../dm_hud.h ../touch_mac.c ../../ios/Sources/dm_touch_controls.c ../hle.h ../dm.h ../dm_input.h ../front.h | $(B) ../dm_prof.c
	clang -O1 -Wno-unused-function -I.. -I../../ios/Sources -o $@ t_hid_receipt.c t_touch_tick_stub.c ../dm_cursor.c ../dm_hud.c ../touch_mac.c ../../ios/Sources/dm_touch_controls.c -lm ../dm_prof.c
$(B)/t_touch_mac: t_touch_mac.c ../touch_mac.c ../dm_cursor.c ../dm_hud.c ../dm_hud.h ../../ios/Sources/dm_touch_controls.c ../../ios/Sources/dm_touch_controls.h ../../host/dm_input.h | $(B)   # 测试 #include 了 touch_mac.c 与 dm_touch_controls.c，须列为依赖（漏列致改源不重编） ../dm_prof.c | The tests #include touch_mac.c and dm_touch_controls.c, so they must be listed as dependencies (missing them means editing the source does not trigger a rebuild) ../dm_prof.c
	clang -std=c11 -Wall -Wextra -Werror -I.. -I../../ios/Sources -o $@ t_touch_mac.c ../dm_cursor.c ../dm_hud.c -lm ../dm_prof.c
$(B)/t_target_rank: t_target_rank.c ../hle_target.c ../dm.h | $(B)
	clang -O1 -Wno-unused-function -I.. -o $@ t_target_rank.c ../hle_target.c
$(B)/t_ctl: t_ctl.c ../dm_ctl.c ../dm_ctl.h ../dm_events.c ../dm_events.h ../dm.h | $(B)
	clang -O1 -Wall -Wextra -Wno-unused-function -I.. -o $@ t_ctl.c ../dm_ctl.c ../dm_events.c
$(B)/t_events: t_events.c ../dm_events.c ../dm_events.h ../dm.h | $(B)
	clang -O1 -Wall -Wextra -Wno-unused-function -I.. -o $@ t_events.c ../dm_events.c
$(B)/t_guest_clock: t_guest_clock.c ../hle_os.c ../hle.h ../dm.h | $(B)
	clang -O1 -Wall -Wno-unused-function -ffunction-sections -fdata-sections -Wl,-dead_strip -I.. -o $@ t_guest_clock.c
$(B)/t_thread_leak: t_thread_leak.c ../thread.c ../dm.h | $(B)
	clang -O1 -Wall -Wno-unused-function -I.. -I../../ios/Sources -o $@ t_thread_leak.c

$(B)/t_interaction_diag: t_interaction_diag.c ../dm_world.c ../dm_unit.h ../touch_mac.h | $(B)
	clang -O1 -Wno-unused-function -Wl,-dead_strip -I.. -o $@ t_interaction_diag.c

$(B)/t_map_diag: t_map_diag.c ../dm_cursor.c ../dm_unit.h | $(B)
	clang -O1 -Wno-unused-function -Wl,-dead_strip -I.. -o $@ t_map_diag.c
$(B)/t_map_guard: t_map_guard.c ../dm_cursor.c ../dm_cursor.h | $(B)
	clang -O1 -Wall -Werror -Wno-unused-function -I.. -Wl,-dead_strip -o $@ t_map_guard.c
$(B)/t_legend: t_legend.c ../dm_padmode.c | $(B)
	clang -O1 -Wall -Werror -Wno-unused-function -I.. -Wl,-dead_strip -o $@ t_legend.c


$(B)/t_loader_weak: t_loader_weak.c ../loader.c ../hle.c ../dm.h ../hle.h | $(B)
	clang -O1 -Wno-deprecated-declarations -I.. -Wl,-dead_strip -o $@ t_loader_weak.c ../hle.c

$(B)/t_loader_reloc: t_loader_reloc.c ../loader.c ../hle.c ../dm.h ../hle.h | $(B)
	clang -O1 -Wno-deprecated-declarations -I.. -Wl,-dead_strip -o $@ t_loader_reloc.c ../hle.c

$(B)/t_loader_layout: t_loader_layout.c ../loader.c ../hle.c ../dm.h ../hle.h | $(B)
	clang -O1 -Wno-deprecated-declarations -I.. -Wl,-dead_strip -o $@ t_loader_layout.c ../hle.c

$(B)/t_unimpl: t_unimpl.c ../hle.c ../dm.h ../hle.h | $(B)
	clang -O1 -Wno-unused-function -Wno-deprecated-declarations -I.. -Wl,-dead_strip -o $@ t_unimpl.c
