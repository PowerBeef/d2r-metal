// Validate the selected archive set and model partial copies using disposable sparse files.
#include "../romfs_validate.h"
#include <dirent.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static int check(int ok, const char *s) { if (!ok) fprintf(stderr, "失败：%s\n", s); return ok; }
static int write_extents(const char *path, long long total, long long kept, long long gap) {
    FILE *f = fopen(path, "wx");
    if (!f) return 0;
    int wrote = fprintf(f, "size %lld\n%lld %lld\n", total, kept, gap);
    return fclose(f) == 0 && wrote > 0;
}

static int archive_fixture(const char *source, const char *fixture) {
    char absolute[4096], file[4200], extent[4240], why[512], rep[2048], expected[256];
    const long long kept = 1000000;
    if (!realpath(source, absolute)) return 0;
    DIR *d = opendir(absolute);
    if (!d) return 0;
    struct dirent *e;
    int copied = 1;
    while ((e = readdir(d))) {
        const char *ext = strrchr(e->d_name, '.');
        if (!ext || strcmp(ext, ".data")) continue;
        char from[4500], to[4500];
        snprintf(from, sizeof from, "%s/%s", absolute, e->d_name);
        snprintf(to, sizeof to, "%s/%s", fixture, e->d_name);
        if (symlink(from, to)) { copied = 0; break; }
    }
    closedir(d);
    if (!copied || !check(dm_romfs_validate(fixture, why, sizeof why), "Archive-only directory")) return 0;

    snprintf(file, sizeof file, "%s/04-00000002.data", fixture);
    snprintf(extent, sizeof extent, "%s.holes", file);
    struct stat st;
    if (stat(file, &st) || st.st_size <= kept + 100 || unlink(file)) return 0;
    const long long full = st.st_size;
    int fd = open(file, O_WRONLY | O_CREAT | O_EXCL, 0600);
    if (fd < 0) return 0;
    int truncated = ftruncate(fd, kept);
    if (close(fd) || truncated) return 0;
    if (!check(!dm_romfs_validate(fixture, why, sizeof why) && strstr(why, "还没拷完"), "Reject a partial archive")) return 0;
    snprintf(expected, sizeof expected, "没拷完：04-00000002.data（1 MB / %.0f MB）", full / 1048576.0);
    int bad = dm_romfs_report(fixture, rep, sizeof rep);
    if (!check(bad == 1 && strstr(rep, "已有 17 / 18") && strstr(rep, expected), "Report the missing extent")) return 0;
    if (!write_extents(extent, full, kept, full - kept) ||
        !check(dm_romfs_validate(fixture, why, sizeof why), "Accept a matching extent table")) return 0;
    if (unlink(extent) || !write_extents(extent, full + 1, kept, full + 1 - kept) ||
        !check(!dm_romfs_validate(fixture, why, sizeof why), "Reject a different archive size")) return 0;
    if (unlink(extent) || !write_extents(extent, full, kept, 100)) return 0;
    return check(!dm_romfs_validate(fixture, why, sizeof why) && strstr(why, "还没拷完"), "Reject incorrect sparse length");
}
int main(void) {
    const char *src = getenv("DM_ROMFS"); if (!src) src = getenv("HOME");
    if (!src) return 1;
    char cmd[4096], why[512], rep[2048], sd[4096]; snprintf(sd, sizeof sd, "%s/data", src);
    if (!check(dm_romfs_validate(sd, why, sizeof why), "原版 RomFS 合格")) { fprintf(stderr, "%s\n", why); return 1; }
    if (!check(dm_romfs_report(sd, rep, sizeof rep) == 0, "完整清单：原版 RomFS 无缺")) return 1;
    {   // 空目录：18 个档案一个都没有。期望值取自 romfs_validate.c 的 need / size 两张表：00-00000001.data 1073741824 字节 = 1.00 GB、17-00000002.data 4496514 字节 = 4 MB | Empty directory: none of the 18 archives is present. Expected values come from the need / size tables in romfs_validate.c: 00-00000001.data 1073741824 bytes = 1.00 GB, 17-00000002.data 4496514 bytes = 4 MB
        char r1[] = "/tmp/dm-romfs-test.XXXXXX"; if (!mkdtemp(r1)) return 1;
        if (!check(!dm_romfs_validate(r1, why, sizeof why) && !strcmp(why, "缺少 00-00000001.data"), "空目录被拒，报第一个档案")) { fprintf(stderr, "%s\n", why); return 1; }
        int bad = dm_romfs_report(r1, rep, sizeof rep);
        if (!check(bad == 18 && strstr(rep, "已有 0 / 18") && strstr(rep, "00-00000001.data（1.00 GB）") && strstr(rep, "17-00000002.data（4 MB）") && !strstr(rep, "没拷完"), "完整清单：缺 18 个逐个列出")) { fprintf(stderr, "%s\n", rep); return 1; }
        // 配置、密钥、清单这些小文件不在核对范围里：放一份内容不对的进去，结论与给玩家的清单都不变，清单里不出现它们的名字
        // Small files such as the config, key and manifests are outside the scope of the check: put in a copy with wrong contents, and neither the verdict nor
        // the list shown to the player changes, and their names do not appear in the list
        snprintf(cmd, sizeof cmd, "printf bad > '%s/.build.config' && printf x > '%s/build_key.txt' && printf x > '%s/archive_manifest.psv'", r1, r1, r1); if (system(cmd)) return 1;
        bad = dm_romfs_report(r1, rep, sizeof rep);
        if (!check(bad == 18 && !strstr(rep, "build") && !strstr(rep, "psv"), "完整清单：不提小文件")) { fprintf(stderr, "%s\n", rep); return 1; }
        snprintf(cmd, sizeof cmd, "rm -rf '%s'", r1); system(cmd);
    }
    // The validator above has already checked the source against its version-specific inventory.
    // No copy of the player's data is needed to test truncation or the extent table.
    char folder[] = "/tmp/dm-romfs-size.XXXXXX";
    if (!mkdtemp(folder)) return 1;
    int ok = archive_fixture(sd, folder);
    DIR *temp = opendir(folder);
    if (!temp) return 1;
    struct dirent *entry;
    while ((entry = readdir(temp))) {
        if (!strcmp(entry->d_name, ".") || !strcmp(entry->d_name, "..")) continue;
        if (unlinkat(dirfd(temp), entry->d_name, 0)) ok = 0;
    }
    closedir(temp);
    return rmdir(folder) || !ok;
}
