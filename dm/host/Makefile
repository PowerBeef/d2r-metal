DM_ROOT ?= $(HOME)/dm-work
# 最低系统版本：图形后端（gfx/nvn/nvn_mtl.m）整个建在 Metal 4 上，macOS 26 才有；不显式写的话编译器取本机系统的版本。
# 打包脚本（tools/mac_app.sh）用 print-macos-min 取同一个数写进 Info.plist，并核程序本体里的数与它相等
# Minimum system version: the graphics backend (gfx/nvn/nvn_mtl.m) is built entirely on Metal 4, which exists from macOS 26; without stating it explicitly the compiler takes the version of the local system.
# The packaging script (tools/mac_app.sh) takes the same number through print-macos-min, writes it into Info.plist, and checks that the number in the executable equals it
MACOS_MIN ?= 27.0   # macOS 27 and later only (iOS 27 and later): Metal 4, no older-API backend
# -O2 since 2026-11-11 (it was -O1): on a camp hold the process runs 2.4% fewer instructions and about 2% fewer cycles (eight ABBA pairs), the translation
# thread 4.9% fewer instructions; -O3 adds another half percent only. The iOS package is built by Xcode at its own level.
CFLAGS=-O2 -g -Wall -Wno-unused-function -mmacosx-version-min=$(MACOS_MIN)
MOVIE_FFMPEG ?= 0
MOVIE_PREFIX ?=
ifeq ($(MOVIE_FFMPEG),1)
ifneq ($(MOVIE_PREFIX),)
# iOS 交叉编译使用已经编好的静态库，不依赖宿主 pkg-config（脚本见 dm/ios/tools/build_ffmpeg_ios.sh）。
CFLAGS += -DDM_MOVIE_FFMPEG=1 -I$(MOVIE_PREFIX)/include
MOVIE_LIBS = $(MOVIE_PREFIX)/lib/libavformat.a $(MOVIE_PREFIX)/lib/libavcodec.a $(MOVIE_PREFIX)/lib/libswscale.a $(MOVIE_PREFIX)/lib/libavutil.a
else
MOVIE_PACKAGES = libavformat libavcodec libavutil libswscale
ifeq ($(shell pkg-config --exists $(MOVIE_PACKAGES) && echo yes),)
$(error MOVIE_FFMPEG=1 requires pkg-config and FFmpeg development libraries, or MOVIE_PREFIX pointing to a static FFmpeg build)
endif
CFLAGS += -DDM_MOVIE_FFMPEG=1 $(shell pkg-config --cflags $(MOVIE_PACKAGES))
MOVIE_LIBS = $(shell pkg-config --libs $(MOVIE_PACKAGES))
endif
endif
# 服务层接管 hle_*.c 按通配纳入：新增文件不改这一行（免合并冲突）
# 一行一个、按字母序（先本目录的，再 ../ 开头的，最后是通配那一项）：加源文件时插到自己的位置，别的分支加的在别的行，变基不再整行冲突
# The service-layer hle_*.c files are included by wildcard: adding a file does not change this line (no merge conflicts)
# One per line, in alphabetical order (first those in this directory, then those starting with ../, the wildcard entry last): insert a new source file at its own place; files added on other branches are on other lines, so rebasing no longer conflicts on the whole line
SRC=\
	app_mac.m \
	crash.c \
	diag.c \
	entry.S \
	front_mac.m \
	hle.c \
	loader.c \
	main.c \
	memstat.m \
	romfs_validate.c \
	dm_actions.c \
	dm_beltauto.c \
	dm_bootlist.c \
	dm_cloudsync.c \
	dm_ctl.c \
	dm_ctl_cmds.c \
	dm_cursor.c \
	dm_cursor_item.c \
	dm_custom.c \
	dm_daytime.c \
	dm_dropfilter.c \
	dm_drophaptic.c \
	dm_engine.c \
	dm_events.c \
	dm_gpuheap.c \
	dm_hud.c \
	dm_i18n.c \
	dm_kbm.c \
	dm_lights.c \
	dm_live.c \
	dm_names.c \
	dm_movie_decode.c \
	dm_namegen.c \
	dm_padmode.c \
	dm_picios.c \
	dm_picrec.c \
	dm_potpick.c \
	dm_cloudmerge.c \
	dm_savebits.c \
	dm_screen_mac.c \
	dm_scrub.c \
	dm_staterep.m \
	dm_tables.c \
	dm_textbox.c \
	dm_textbox_core.c \
	dm_textinput.c \
	dm_townwp.c \
	dm_turnsmooth.c \
	dm_uiscreen.c \
	dm_update.c \
	dm_video.c \
	dm_world.c \
	dm_prof.c \
	dm_sampler.c \
	thread.c \
	touch_mac.c \
	../ios/Sources/cloud_ios.m \
	../ios/Sources/dm_gamepad.m \
	../ios/Sources/dm_touch_controls.c \
	../ios/Sources/dm_vkbd.c \
	../ios/Sources/dm_vkbd_ui.m \
	$(sort $(wildcard hle_*.c))
# NVN 空设备 + nn::vi（dm/gfx/）
# 按通配纳入 dm/gfx 与 dm/gfx/nvn 下的源（tests/ metal/ 不进宿主）：新增文件不改这一行
# NVN null device + nn::vi (dm/gfx/)
# Sources under dm/gfx and dm/gfx/nvn are included by wildcard (tests/ and metal/ do not go into the host): adding a file does not touch this line
GFX=$(sort $(wildcard ../gfx/*.c ../gfx/nvn/*.c ../gfx/nvn/*.m ../gfx/nvn/*.S ../gfx/tex/*.c ../gfx/tex/*.m))
GFX_H=$(sort $(wildcard ../gfx/nvn/*.h ../gfx/nvn/*.inc ../gfx/nvn/include/*.h ../gfx/tex/*.h))
# 第三方：libdeflate 只编解压相关源（TACT BLTE zlib 块，hle_tact.c）
# Third party: only the decompression-related sources of libdeflate are built (TACT BLTE zlib blocks, hle_tact.c)
LIBDEFLATE=../third_party/libdeflate/lib/deflate_decompress.c ../third_party/libdeflate/lib/zlib_decompress.c ../third_party/libdeflate/lib/adler32.c ../third_party/libdeflate/lib/utils.c ../third_party/libdeflate/lib/arm/cpu_features.c
.DEFAULT_GOAL := dmhost   # 下面先写了表头生成规则，缺省目标要明说（否则 make 只生成表头、不编宿主） | The header generation rules are written first below, so the default goal must be stated explicitly (otherwise make only generates the headers and does not build the host)
print-macos-min:
	@echo $(MACOS_MIN)
# 由原版表生成的头文件：不进仓库，构建时从玩家自己的游戏文件（Switch 版 3.4.95035 的 Update/RomFS）生成；路径用环境变量 DM_ROMFS_SRC 指定
# Headers generated from the original game's tables: not checked into the repository, generated at build time from the player's own game files (Update/RomFS of Switch version 3.4.95035); the path is given by the environment variable DM_ROMFS_SRC
ROMFS?=$(or $(DM_ROMFS_SRC),$(DM_ROOT)/data/switch/3.4.95035/Update/RomFS)
GENH=dm_hud_exp.h
# The Mac host reads the same table at start (dm_tables.h) instead of compiling it in, so it builds without the game's files and can be shipped
# (dm/tools/install.py generates it on the player's Mac). It is made next to dmhost when the game files are here; the iOS app keeps the header
TABLES=tables/hud_exp.tsv
# Make's wildcard splits a path at spaces and can match just its first directory.
HAVE_ROMFS:=$(shell test -f "$(ROMFS)/data/build_manifest.psv" && echo yes)
NEED_ROMFS=@test -f "$(ROMFS)/data/build_manifest.psv" || { echo "🔴 没找到游戏文件：$(ROMFS)/data/build_manifest.psv。把 Switch 版 3.4.95035 的 Update/RomFS 放到这里，或用环境变量 DM_ROMFS_SRC 指过去（见 dm/README.md「从你的游戏文件生成资源」）"; exit 1; }
dm_hud_exp.h: ../ios/tools/gen_hud_exp.py ../ios/tools/romfs_art.py
	$(NEED_ROMFS)
	python3 ../ios/tools/gen_hud_exp.py "$(ROMFS)" > $@.tmp && mv $@.tmp $@
tables: $(TABLES)
tables/hud_exp.tsv: ../ios/tools/gen_hud_exp.py ../ios/tools/romfs_art.py
	$(NEED_ROMFS)
	@mkdir -p tables
	python3 ../ios/tools/gen_hud_exp.py --tsv "$(ROMFS)" $@.tmp && mv $@.tmp $@
# Use the host build's real flags and source set for clangd in each checkout.
HOST_FLAGS = $(CFLAGS) -I. -I../gfx/nvn/include -fobjc-arc
HOST_SOURCES = $(SRC) $(GFX) $(LIBDEFLATE)
.PHONY: compdb
compdb:
	@python3 ../tools/compdb.py "$$(xcrun --find clang)" -isysroot "$$(xcrun --sdk macosx --show-sdk-path)" $(HOST_FLAGS) -- $(HOST_SOURCES)

dmhost: $(SRC) $(GFX) $(LIBDEFLATE) dm.h hle.h dm_renderer_layout.h dm_input.h dm_s3lv.h dm_screen_mac.h dm_gpuheap.h dm_geom.h front.h touch_mac.h dm_cursor.h dm_movie_decode.h dm_i18n_tab.h app_mac_overlay.h ../ios/Sources/dm_touch_controls.[ch] ../ios/Sources/dm_vkbd.h ../ios/Sources/dm_vkbd_ui.h $(GFX_H) dm_tables.h | $(if $(HAVE_ROMFS),$(TABLES))
	clang $(HOST_FLAGS) -o $@ $(HOST_SOURCES) $(MOVIE_LIBS) -framework Cocoa -framework QuartzCore -framework Metal -framework MetalFX -framework AudioToolbox -framework CoreAudio -framework ImageIO -framework UniformTypeIdentifiers -framework GameController -framework Network -framework IOKit
# 消毒器版宿主（调试用，不在缺省目标里）：make dmhost_asan（地址 + 未定义行为）/ dmhost_ubsan / dmhost_tsan；只插桩宿主代码，游戏程序不插桩。
# 场景运行器经 SCN_DMHOST 用它：SCN_DMHOST=dm/host/dmhost_asan python3 dm/tools/scenario.py run …（dm/verify/debugging.md）
# Sanitizer builds of the host (for debugging, not in the default targets): make dmhost_asan (address + undefined behaviour) / dmhost_ubsan / dmhost_tsan; only host code is instrumented, the game program is not.
# The scenario runner uses one through SCN_DMHOST: SCN_DMHOST=dm/host/dmhost_asan python3 dm/tools/scenario.py run ... (dm/verify/debugging.md)
# 地址消毒不插桩栈帧（-asan-stack=0）：宿主代码多半跑在游戏自己给的线程栈上（有的只有十几 KiB），带红区的栈帧会撑爆它，丢下的红区标记还会让游戏复用那块内存时误报；堆与全局变量照查
# AddressSanitizer does not instrument stack frames (-asan-stack=0): host code mostly runs on thread stacks the game provides (some only a dozen or so KiB), frames with redzones would overflow them, and abandoned redzone marks would be falsely reported when the game reuses that memory; heap and globals are still checked
SAN_asan=-fsanitize=address,undefined -mllvm -asan-stack=0
SAN_ubsan=-fsanitize=undefined
SAN_tsan=-fsanitize=thread
dmhost_asan dmhost_ubsan dmhost_tsan: $(SRC) $(GFX) $(LIBDEFLATE) dm.h hle.h dm_renderer_layout.h dm_input.h dm_s3lv.h dm_screen_mac.h dm_gpuheap.h dm_geom.h front.h touch_mac.h dm_cursor.h dm_movie_decode.h dm_i18n_tab.h app_mac_overlay.h ../ios/Sources/dm_touch_controls.[ch] ../ios/Sources/dm_vkbd.h ../ios/Sources/dm_vkbd_ui.h $(GFX_H) dm_tables.h | $(if $(HAVE_ROMFS),$(TABLES))
	clang $(CFLAGS) $(SAN_$(@:dmhost_%=%)) -fno-omit-frame-pointer -I. -I../gfx/nvn/include -fobjc-arc -o $@ $(SRC) $(GFX) $(LIBDEFLATE) $(MOVIE_LIBS) -framework Cocoa -framework QuartzCore -framework Metal -framework MetalFX -framework AudioToolbox -framework CoreAudio -framework ImageIO -framework UniformTypeIdentifiers -framework GameController -framework Network -framework IOKit
