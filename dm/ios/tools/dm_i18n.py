#!/usr/bin/env python3
"""我们自己加的界面文字的多语表：唯一来源 dm/i18n/ui_text.tsv（键 / 中文 / English / Español / Español MX / Русский / 한국어 / 用在哪）。
做法 = 把每一行作为新条目追加进原版字符串表 ui.json（RomFS 覆盖层，与 touch_strings 同一套机制）：zhCN / zhTW 列 = 中文（繁体玩家读简体比读英文顺），
esES 列 = Español，esMX 列 = Español MX（空 = 同 Español；只在拉美官方用词与 esES 不同时填），ruRU 列 = Русский，koKR 列 = 한국어，其余 7 种语言列 = English。
这样布局里写「@键」、宿主用原版取串 main+0x7f5630 取，语言切换由原版自己重装字符串表完成（SetLanguage，r34 起不剪），不用我们另跟语言。"""
import csv, json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
TABLE = os.path.join(HERE, '..', '..', 'i18n', 'ui_text.tsv')
LANGS = ('enUS', 'zhTW', 'deDE', 'esES', 'frFR', 'itIT', 'koKR', 'plPL', 'esMX', 'jaJP', 'ptBR', 'ruRU', 'zhCN')   # 原版条目的列序 | column order of the original entries
ID0 = 300000   # 原版全部字符串表最大 id 251780；我们的条目从这里起按表序编号 | the largest id across all original string tables is 251780; our entries are numbered from here in table order

PROPER = '老机型补充包|D2R Mobile Resources|D2R Mobile|D2R Metal'   # 英文里唯一许可的中文：App 显示名与资源文件夹名（玩家在桌面 /「文件」里看到的就是这几个字；d2r-metal 的显示名是 D2R Metal，资源文件夹与安卓仍叫 D2R Mobile） | the only Chinese allowed in English text: the App display name and the asset folder name (these are the very characters the player sees on the home screen / in "Files"; renaming is a separate matter, see open items 6 and 7 of the inventory)
FMT = re.compile(r'%[-+ #0-9.]*(?:ll|l|h|z)?[a-zA-Z@%]')   # printf / strftime / NSString 占位符：中英两列必须同序同类（运行时拿英文串当格式串用） | printf / strftime / NSString placeholders: the Chinese and English columns must match in order and type (at run time the English string is used as a format string)

# 英文字数闸：定宽栏里的英文上限（字符数，占位符按 3 个字符算），按 Mac 截图量出的栏宽 ÷ 该字号下英文平均字宽、再留一个字符余量。
# 原先只给大秘境面板用（「This Rift will be lost」截断出框没被人眼拦住）；大秘境删掉后表是空的，机制留着给以后的定宽栏
# English length gate: English limits for fixed-width fields (in characters, a placeholder counts as 3), from the field width measured on Mac screenshots ÷ the average English
# character width at that font size, with one character of margin. It used to serve only the Greater Rift panel ("This Rift will be lost" ran out of its box unnoticed);
# with the Rift removed the table is empty, and the mechanism stays for future fixed-width fields
EN_LIMITS = ()
# 宿主把整串抄进定长缓冲区的键：各语言 UTF-8 字节数（不含结尾的 0）的上限。超了会被截断（原先有一条俄语译文正好 48 字节、
# 缓冲区 48 字节，结尾的「)」丢了、串表里的长度还按 48 算）。只管原样整串抄进去的，带占位符拼出来的不在这里
# Keys whose whole string the host copies into a fixed-size buffer: the limit on the UTF-8 byte length (without the trailing 0) in every language. Longer ones are truncated (a Russian translation used to be
# exactly 48 bytes in a 48-byte buffer: the closing ")" was lost and the length in the string table still said 48). Only strings copied whole are listed here, not ones assembled with placeholders
BYTE_LIMITS = (
    (r'dmCloudMerge(Back|Full)', 255),                                                 # dm_cloudmerge.c g_notice[256]
    (r'dmCloudConflict', 511),        # dm_i18n.c dm_game_notice line[512]
)
# 键只许字母数字：布局里「@键」的解析遇到 _ 就断（@dmCustom_auto_mana 显示成「丢失字符串_auto_mana」，Mac 上的 iOS 包实测）
# 英文界面下也要写汉字的键（自定义页语言那一行：切错语言的人得看得懂）。只许用在指定了全球字体 BlizzardGlobal 的文字控件上——英文界面缺省字体没有汉字
# Keys may only contain letters and digits: the layout's "@key" parsing stops at _ (@dmCustom_auto_mana was shown as "missing string_auto_mana", measured in the iOS package on a Mac)
# Keys that must show Chinese characters in the English UI as well (the language row of the Custom page: someone who switched to the wrong language has to be able to read it). Only allowed on text controls that specify the global font BlizzardGlobal -- the default font of the English UI has no Chinese characters
EN_HAS_ZH = {'dmCustomLangZh', 'dmCustomLangHintZh'}
def rows(*, launcher=False):
    """[(键, 中文, English, Español, Español MX, Русский, 한국어)]；Español MX 空 = 同 Español。"""
    out = []
    with open(TABLE, encoding='utf-8') as f:
        for r in csv.DictReader(f, delimiter='\t'):
            k = r['键']; zh, en, es, mx, ru, ko = (r[c].replace('\\n', '\n') for c in ('中文', 'English', 'Español', 'Español MX', 'Русский', '한국어'))
            if not re.fullmatch(r'dm[A-Za-z0-9]+', k) or not zh or not en or not es or not ru or not ko: raise SystemExit('dm_i18n：表里这一行不对：%r' % r)
            mx = mx or es
            for nm, t in (('英文', en), ('西语', es), ('拉美西语', mx), ('俄语', ru), ('韩语', ko)):   # 韩文字母不在汉字区间里，韩语列同样不许混进汉字
                if k not in EN_HAS_ZH and re.search(r'[　-鿿＀-￯]', re.sub(PROPER, '', t)): raise SystemExit('dm_i18n：%s 的%s里有中文字符：%r' % (k, nm, t))
                if FMT.findall(zh) != FMT.findall(t): raise SystemExit('dm_i18n：%s 的中文与%s占位符不一致：%s / %s' % (k, nm, FMT.findall(zh), FMT.findall(t)))
                if t.count('\n') != en.count('\n'): raise SystemExit('dm_i18n：%s 的%s换行数与英文不同（行高按行数排）：%r' % (k, nm, t))
            lim = next((n for pat, n in EN_LIMITS if re.fullmatch(pat, k)), None)   # 字数闸（见 EN_LIMITS；西语 / 俄语 / 韩语同一栏同一上限）
            for nm, t in (('英文', en), ('西语', es), ('拉美西语', mx), ('俄语', ru), ('韩语', ko)):
                if lim is not None and len(FMT.sub('000', t).split('\n')[0]) > lim: raise SystemExit('dm_i18n：%s 的%s「%s」%d 个字符，超过这一栏的上限 %d（会顶框 / 被截断；压短，或给这一栏做专用的小字号控件）' % (k, nm, t, len(FMT.sub('000', t).split('\n')[0]), lim))
            blim = next((n for pat, n in BYTE_LIMITS if re.fullmatch(pat, k)), None)   # 字节闸（见 BYTE_LIMITS） | byte gate (see BYTE_LIMITS)
            for nm, t in (('中文', zh), ('英文', en), ('西语', es), ('拉美西语', mx), ('俄语', ru), ('韩语', ko)):
                if blim is not None and len(t.encode()) > blim: raise SystemExit('dm_i18n：%s 的%s %d 字节，超过宿主定长缓冲区放得下的 %d 字节（见 BYTE_LIMITS；压短，或把那个缓冲区加大）' % (k, nm, len(t.encode()), blim))
            out.append((k, zh, en, es, mx, ru, ko))
    ks = [r[0] for r in out]
    if len(set(ks)) != len(ks): raise SystemExit('dm_i18n：键重复：%s' % sorted({k for k in ks if ks.count(k) > 1}))
    # Launcher-only strings never acquire game string IDs or change the host table.
    return [row for row in out if row[0].startswith('dmLauncher') == launcher]

def launcher_source():
    """Use the English column to match the standalone Mac launcher's language."""
    lines = ['// Generated Mac launcher text from dm/i18n/ui_text.tsv by dm_i18n.py --launcher.',
             'public enum LauncherText {']
    for key, _, english, *_ in rows(launcher=True):
        lines.append(f'    public static let {key} = {json.dumps(english, ensure_ascii=False)}')
    return '\n'.join(lines + ['}', ''])

def build(romfs, outdir, repl):
    """repl：前面步骤已换的 {包内逻辑路径: 本地文件}。返回 ({包内逻辑路径: 本地文件}, 条数)。 | repl: {logical path in the package: local file} already replaced by earlier steps. Returns ({logical path in the package: local file}, entry count)."""
    import touch_layout   # 用时再导：touch_layout 自己在模块层要读本表（自定义页行数），顶层互导会半初始化 | imported at use time: touch_layout itself reads this table at module level (row count of the Custom page), and a top-level mutual import would leave it half-initialized
    path, text = touch_layout.read_layout(romfs, None, suffix='/lng/strings/ui.json')
    prev = repl.get(path.lower())
    if prev: text = open(prev, encoding='utf-8-sig').read()
    have = set(re.findall(r'"Key":\s*"((?:[^"\\]|\\.)*)"', text))
    rs = rows()
    clash = [r[0] for r in rs if r[0] in have]
    if clash: raise SystemExit('dm_i18n：键和原版重名：%s' % clash)
    col = lambda l, zh, en, es, mx, ru, ko: zh if l in ('zhCN', 'zhTW') else es if l == 'esES' else mx if l == 'esMX' else ru if l == 'ruRU' else ko if l == 'koKR' else en
    add = [{'id': ID0 + i, 'Key': k, **{l: col(l, zh, en, es, mx, ru, ko) for l in LANGS}} for i, (k, zh, en, es, mx, ru, ko) in enumerate(rs)]
    end = text.rstrip().rindex(']')
    body = ',\n'.join('  ' + json.dumps(e, ensure_ascii=False) for e in add)
    text = text[:end].rstrip() + ',\n' + body + '\n' + text[end:]
    json.loads(text)   # 拼完还是合法 JSON | still valid JSON after assembly
    o = os.path.join(outdir, 'i18n_ui.json'); open(o, 'w', encoding='utf-8-sig', newline='').write(text)
    return {path.lower(): o}, len(add)

def header():
    """dm/host/dm_i18n_tab.h 的内容（游戏外画的字用的编译期表）。 | Contents of dm/host/dm_i18n_tab.h (the compile-time table for text drawn outside the game)."""
    c = lambda s: json.dumps(s, ensure_ascii=False)   # JSON 串的转义在 C 里同样成立（\n \" \\） | JSON string escapes are equally valid in C (newline, double quote, backslash)
    out = ['// 生成文件，勿手改：python3 dm/ios/tools/dm_i18n.py --header > dm/host/dm_i18n_tab.h（表 dm/i18n/ui_text.tsv）', '#pragma once',
           'static const struct { const char *k, *zh, *en, *es, *mx, *ru, *ko; } k_dm_i18n[] = {']
    out += ['    { %s, %s, %s, %s, %s, %s, %s },' % (c(k), c(zh), c(en), c(es), c(mx), c(ru), c(ko)) for k, zh, en, es, mx, ru, ko in rows()]
    return '\n'.join(out + ['};', ''])

if __name__ == '__main__':
    import sys
    if sys.argv[1:] == ['--header']: sys.stdout.write(header())
    elif sys.argv[1:] == ['--launcher']: sys.stdout.write(launcher_source())
    elif sys.argv[1:] == ['--check']:   # 单测：表与入库的头文件一致 | unit test: the table matches the checked-in header file
        h = os.path.join(HERE, '..', '..', 'host', 'dm_i18n_tab.h')
        if open(h, encoding='utf-8').read() != header(): raise SystemExit('dm_i18n：dm/host/dm_i18n_tab.h 过期，重跑 python3 dm/ios/tools/dm_i18n.py --header > dm/host/dm_i18n_tab.h')
        swift = os.path.join(HERE, '..', '..', 'launcher', 'Sources', 'LauncherCore', 'LauncherText.swift')
        with open(swift, encoding='utf-8') as source:
            if source.read() != launcher_source():
                raise SystemExit('【红】 Regenerate LauncherText.swift with dm_i18n.py --launcher')
        print('dm_i18n OK %d 条' % len(rows()))
    else: raise SystemExit('用法：dm_i18n.py --header | --check')
