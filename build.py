#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MerlinLucky 打包脚本

一次产出两个安装包，以后所有改动都同时出这两份：

  MerlinLucky_v<ver>_armv7.tar.gz  -> 386 梅林 armv7（.valid: hnd/qca/mtk/ipq32/ipq64）
  MerlinLucky_v<ver>_k3.tar.gz     -> 斐讯 K3 等 armsoft 384（.valid: arm384，内核 2.6）

两个包只有 .valid 不同，其余内容完全一致（同一个 install.sh 同时兼容 4.1+ 与 2.6.x 内核）。

用法：
    python3 build.py --version 2.0.5              # 打包并回写 config.json.js / lucky/version
    python3 build.py --version 2.0.5 --no-config  # 只打包，不改仓库里的版本与 md5
    python3 build.py --check                      # 只校验输出目录里已有的包
"""

from __future__ import print_function

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC_DIR = "lucky"
PACKAGE_PREFIX = "MerlinLucky"

# 平台变体：valid 决定 koolshare 软件中心在哪些机型上允许安装
VARIANTS = [
    dict(
        key="armv7",
        label="386 梅林 armv7（hnd / qca / mtk / ipq32 / ipq64）",
        valid="hnd\nqca\nmtk\nipq32\nipq64\n",
        primary=True,
    ),
    dict(
        key="k3",
        label="斐讯 K3 等 armsoft arm384（armv7l，内核 2.6.x）",
        valid="arm384\n",
        primary=False,
    ),
]

# 需要强制为 LF 的文本文件（其余文件按二进制原样打包，避免破坏 UPX 内核）
TEXT_FILES = set(["install.sh", "uninstall.sh", ".valid", "version"])
TEXT_PREFIXES = ("scripts/", "webs/")
EXEC_FILES = set(["install.sh", "uninstall.sh", "bin/lucky"])

REQUIRED = (
    "lucky/.valid",
    "lucky/version",
    "lucky/install.sh",
    "lucky/uninstall.sh",
    "lucky/bin/lucky",
    "lucky/bin/lucky_base.lkcf",
    "lucky/res/icon-lucky.png",
    "lucky/scripts/lucky_config.sh",
    "lucky/webs/Module_lucky.asp",
)


def is_text(inner):
    return inner in TEXT_FILES or inner.startswith(TEXT_PREFIXES)


def source_files():
    """优先用 git 索引里的文件清单，避免把临时文件/旧包带进安装包。"""
    try:
        out = subprocess.check_output(
            ["git", "ls-files", SRC_DIR], cwd=ROOT, stderr=subprocess.STDOUT
        )
        files = [p.strip() for p in out.decode("utf-8").splitlines() if p.strip()]
        if files:
            return files
    except Exception:
        pass
    files = []
    for base, _dirs, names in os.walk(os.path.join(ROOT, SRC_DIR)):
        for n in names:
            full = os.path.join(base, n)
            files.append(os.path.relpath(full, ROOT).replace(os.sep, "/"))
    return sorted(files)


def read_file(rel):
    with open(os.path.join(ROOT, rel), "rb") as f:
        data = f.read()
    if is_text(rel[len(SRC_DIR) + 1:]):
        # Windows 工作区可能是 CRLF，统一成 LF 再进包
        data = data.replace(b"\r\n", b"\n")
    return data


def md5_of(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_one(version, variant, out_dir, files):
    name = "%s_v%s_%s.tar.gz" % (PACKAGE_PREFIX, version, variant["key"])
    out_path = os.path.join(out_dir, name)
    stage = tempfile.mkdtemp(prefix="mlstage_")
    try:
        for rel in files:
            inner = rel[len(SRC_DIR) + 1:]
            dest = os.path.join(stage, SRC_DIR, inner.replace("/", os.sep))
            parent = os.path.dirname(dest)
            if parent and not os.path.isdir(parent):
                os.makedirs(parent)
            data = read_file(rel)
            if inner == ".valid":
                data = variant["valid"].encode("utf-8")
            with open(dest, "wb") as f:
                f.write(data)

        def _filter(info):
            info.uid = 0
            info.gid = 0
            info.uname = "root"
            info.gname = "root"
            inner = info.name[len(SRC_DIR) + 1:]
            if inner in EXEC_FILES:
                info.mode = 0o755
            elif info.isdir():
                info.mode = 0o755
            else:
                info.mode = 0o644
            return info

        if os.path.exists(out_path):
            os.remove(out_path)
        tar = tarfile.open(out_path, "w:gz", format=tarfile.USTAR_FORMAT)
        try:
            tar.add(os.path.join(stage, SRC_DIR), arcname=SRC_DIR, filter=_filter)
        finally:
            tar.close()
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    return out_path


def check_package(path):
    """校验：结构完整、文本文件无 CR、关键文件有执行位。"""
    problems = []
    with tarfile.open(path, "r:gz") as tar:
        names = tar.getnames()
        for need in REQUIRED:
            if need not in names:
                problems.append("缺少 %s" % need)
        for m in tar.getmembers():
            if not m.isfile():
                continue
            inner = m.name[len(SRC_DIR) + 1:]
            data = tar.extractfile(m).read()
            if is_text(inner) and b"\r" in data:
                problems.append("%s 含 CR 字节（%d 个）" % (m.name, data.count(b"\r")))
            if inner in EXEC_FILES and not (m.mode & 0o111):
                problems.append("%s 缺少执行位" % m.name)
        valid = tar.extractfile("lucky/.valid").read().decode("utf-8")
        ver = tar.extractfile("lucky/version").read().decode("utf-8").strip()
    return problems, valid.split(), ver


def update_config(version, md5):
    cfg_path = os.path.join(ROOT, "config.json.js")
    with open(cfg_path, "rb") as f:
        text = f.read().decode("utf-8")
    text = re.sub(r'"md5":\s*"[0-9a-f]*"', '"md5": "%s"' % md5, text)
    text = re.sub(r'"version":\s*"[^"]*"', '"version": "%s"' % version, text)
    if '"md5"' not in text:
        text = text.replace(
            '"version": "%s"' % version, '"md5": "%s",\n    "version": "%s"' % (md5, version)
        )
    with open(cfg_path, "wb") as f:
        f.write(text.replace("\r\n", "\n").encode("utf-8"))

    ver_path = os.path.join(ROOT, SRC_DIR, "version")
    with open(ver_path, "wb") as f:
        f.write((version + "\n").encode("utf-8"))


def do_check(out_dir):
    rc = 0
    for v in VARIANTS:
        cands = sorted(
            f for f in os.listdir(out_dir)
            if f.startswith(PACKAGE_PREFIX + "_v") and f.endswith("_%s.tar.gz" % v["key"])
        )
        if not cands:
            print("[缺少] 未找到 %s 变体的安装包" % v["key"])
            rc = 1
            continue
        path = os.path.join(out_dir, cands[-1])
        problems, valid, ver = check_package(path)
        print("%s  md5=%s  大小=%d  .valid=%s  内核版本=%s"
              % (cands[-1], md5_of(path), os.path.getsize(path), ",".join(valid), ver))
        if problems:
            rc = 1
            for p in problems:
                print("  [问题] %s" % p)
        else:
            print("  校验通过")
    return rc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", help="版本号，如 2.0.5（须与 tag 数字一致）")
    ap.add_argument("--out", default=ROOT, help="输出目录，默认仓库根目录")
    ap.add_argument("--no-config", action="store_true", help="不改 config.json.js 与 lucky/version")
    ap.add_argument("--check", action="store_true", help="只校验输出目录里已有的包")
    args = ap.parse_args()

    out_dir = os.path.abspath(args.out)
    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)

    if args.check:
        return do_check(out_dir)

    if not args.version:
        ap.error("--version 必填（或用 --check 校验已有包）")

    version = args.version
    if not re.match(r"^[0-9]+(\.[0-9]+)*$", version):
        print("版本号格式不合法：%s" % version)
        return 2

    # lucky/version 要进包，先写盘
    with open(os.path.join(ROOT, SRC_DIR, "version"), "wb") as f:
        f.write((version + "\n").encode("utf-8"))

    files = source_files()
    print("源文件 %d 个" % len(files))

    built = []
    rc = 0
    for v in VARIANTS:
        path = build_one(version, v, out_dir, files)
        md5 = md5_of(path)
        size = os.path.getsize(path)
        built.append((v, path, md5, size))
        print("\n[%s] %s" % (v["key"], v["label"]))
        print("  包    : %s (%d 字节)" % (os.path.basename(path), size))
        print("  md5   : %s" % md5)
        problems, valid, ver = check_package(path)
        print("  .valid: %s   版本: %s" % (", ".join(valid), ver))
        if problems:
            rc = 1
            for p in problems:
                print("  [问题] %s" % p)
        else:
            print("  校验  : 通过（文本无 CR，执行位正常）")

    md5_file = os.path.join(out_dir, "md5sum.txt")
    with open(md5_file, "wb") as f:
        for _v, path, md5, _size in built:
            f.write(("%s  %s\n" % (md5, os.path.basename(path))).encode("utf-8"))
    print("\nmd5 清单: %s" % md5_file)

    if not args.no_config:
        primary = [b for b in built if b[0]["primary"]][0]
        update_config(version, primary[2])
        print("已回写 config.json.js：version=%s md5=%s（对应 %s）"
              % (version, primary[2], os.path.basename(primary[1])))
        print("k3 包的 md5 见 md5sum.txt；离线安装不做 md5 校验，不影响安装。")

    return rc


if __name__ == "__main__":
    sys.exit(main())
