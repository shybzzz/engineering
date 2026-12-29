"""
Вбудовує веб-застосунок із теки web/ у прошивку.

Запускається PlatformIO перед кожним збиранням (extra_scripts у platformio.ini),
а також вручну:  python tools/embed_web.py

Кожен файл із web/ стискається gzip і потрапляє у флеш-пам'ять як є; браузер
розпаковує його сам (заголовок Content-Encoding: gzip). Результат:

  .pio/web/<n>.gz        стиснуті файли
  src/web_assets.S       підключає їх до прошивки (.incbin)
  src/web_assets.cpp     таблиця: адреса на сайті -> дані, тип, мітка версії

Обидва файли в src/ створюються автоматично — редагувати їх не треба.
"""

import gzip
import hashlib
import os
import sys

MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".bin": "application/octet-stream",
}
SKIP_SUFFIXES = (".txt", ".md", ".map")     # ліцензії та нотатки у прошивку не йдуть


def build(project_dir):
    web_dir = os.path.join(project_dir, "web")
    out_dir = os.path.join(project_dir, ".pio", "web")
    src_dir = os.path.join(project_dir, "src")
    os.makedirs(out_dir, exist_ok=True)

    files = []
    for root, _dirs, names in os.walk(web_dir):
        for name in names:
            if name.endswith(SKIP_SUFFIXES):
                continue
            full = os.path.join(root, name)
            url = "/" + os.path.relpath(full, web_dir).replace(os.sep, "/")
            files.append((url, full))
    files.sort()

    asm = []
    table = []
    total_raw = 0
    total_gz = 0
    for index, (url, full) in enumerate(files):
        with open(full, "rb") as f:
            raw = f.read()
        packed = gzip.compress(raw, compresslevel=9, mtime=0)
        tag = hashlib.md5(raw).hexdigest()[:10]
        gz_path = os.path.join(out_dir, "%d.gz" % index)
        with open(gz_path, "wb") as f:
            f.write(packed)
        total_raw += len(raw)
        total_gz += len(packed)

        mime = MIME.get(os.path.splitext(full)[1].lower(), "application/octet-stream")
        sym = "web_asset_%d" % index
        asm.append(
            "    // %s  (%d -> %d байт, %s)\n"
            "    .global %s_start\n%s_start:\n"
            '    .incbin "%s"\n'
            "    .global %s_end\n%s_end:\n"
            % (url, len(raw), len(packed), tag, sym, sym, gz_path.replace("\\", "/"), sym, sym)
        )
        table.append((url, mime, tag, sym))

    asm_text = (
        "// Створено tools/embed_web.py — не редагувати.\n"
        "    .section .rodata.web_assets,\"a\"\n"
        "    .align 4\n" + "\n".join(asm)
    )

    cpp = [
        "// Створено tools/embed_web.py — не редагувати.",
        '#include "web_assets.h"',
        "",
    ]
    for _url, _mime, _tag, sym in table:
        cpp.append('extern const uint8_t %s_start[] asm("%s_start");' % (sym, sym))
        cpp.append('extern const uint8_t %s_end[]   asm("%s_end");' % (sym, sym))
    cpp.append("")
    cpp.append("const WebAsset WEB_ASSETS[] = {")
    for url, mime, tag, sym in table:
        cpp.append('  {"%s", "%s", "\\"%s\\"", %s_start, %s_end},' % (url, mime, tag, sym, sym))
    cpp.append("};")
    cpp.append("const size_t WEB_ASSET_COUNT = %d;" % len(table))
    cpp_text = "\n".join(cpp) + "\n"

    changed = False
    for name, text in (("web_assets.S", asm_text), ("web_assets.cpp", cpp_text)):
        path = os.path.join(src_dir, name)
        old = None
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                old = f.read()
        if old != text:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            changed = True

    print(
        "embed_web: %d файлів, %d КБ -> %d КБ у прошивці%s"
        % (len(table), total_raw // 1024, total_gz // 1024, "" if changed else " (без змін)")
    )


try:
    Import("env")  # noqa: F821 — є лише під PlatformIO
    build(env.subst("$PROJECT_DIR"))  # noqa: F821
except NameError:
    build(os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[0]))))
