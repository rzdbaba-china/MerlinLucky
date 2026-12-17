#!/bin/sh
# MerlinLucky 安装脚本沙盒自测：在沙盒里把两条线（armv7 / k3）各装一遍
# 用法：sh selftest_install.sh <仓库目录>
ROOT="${1:-$(cd "$(dirname "$0")/.." && pwd)}"
WORK=/tmp/ml_selftest
SBX=$WORK/sbx
pass=0; fail=0

ck() { # ck 描述 实际 期望
  if [ "$2" = "$3" ]; then echo "   ok    $1"; pass=$((pass+1))
  else echo "   FAIL  $1  期望[$3] 实际[$2]"; fail=$((fail+1)); fi
}

mkstub() { # mkstub 路径 内容
  printf '%s\n' "$2" > "$1"; chmod +x "$1"
}

setup() {
  rm -rf "$WORK"; mkdir -p "$SBX/koolshare/bin" "$SBX/koolshare/scripts" \
    "$SBX/koolshare/res" "$SBX/koolshare/webs" "$SBX/koolshare/init.d" \
    "$SBX/koolshare/configs" "$SBX/usr/bin" "$SBX/www" "$SBX/stubs" "$SBX/state" "$SBX/tmp"
  touch "$SBX/usr/bin/skipd"
  echo ": noop" > "$SBX/koolshare/scripts/base.sh"
  echo "OLDBIN" > "$SBX/koolshare/bin/lucky"
  echo "x" > "$SBX/www/form_style.css"

  mkstub "$SBX/stubs/uname" '#!/bin/sh
case "$1" in
  -r) echo "${KVER:-4.1.52}" ;;
  -m) echo "armv7l" ;;
  -o) echo "Linux" ;;
  *) echo "Linux" ;;
esac'
  mkstub "$SBX/stubs/nvram" '#!/bin/sh
[ "$1" = "get" ] || exit 0
case "$2" in
  odmpid) echo "" ;;
  productid) echo "K3" ;;
  *) echo "" ;;
esac'
  mkstub "$SBX/stubs/dbus" "#!/bin/sh
DB=\"$SBX/state/dbus\"
touch \"\$DB\"
if [ \"\$1\" = \"get\" ]; then
  sed -n \"s/^\$2=//p\" \"\$DB\" | tail -n1
elif [ \"\$1\" = \"set\" ]; then
  KEY=\$(echo \"\$2\" | cut -d= -f1); VAL=\$(echo \"\$2\" | cut -d= -f2-)
  grep -v \"^\${KEY}=\" \"\$DB\" > \"\$DB.tmp\" 2>/dev/null; mv \"\$DB.tmp\" \"\$DB\"
  echo \"\${KEY}=\${VAL}\" >> \"\$DB\"
fi"
  mkstub "$SBX/stubs/cru" '#!/bin/sh
exit 0'
  mkstub "$SBX/stubs/pidof" '#!/bin/sh
exit 1'
  mkstub "$SBX/stubs/logger" '#!/bin/sh
exit 0'
  mkstub "$SBX/stubs/service" '#!/bin/sh
exit 0'
  mkstub "$SBX/stubs/sync" '#!/bin/sh
exit 0'
  mkstub "$SBX/stubs/df" '#!/bin/sh
echo "Filesystem 1024-blocks Used Available Capacity Mounted on"
echo "/dev/x 80000 40000 ${FAKE_FREE:-60000} 50% /jffs"'
  export PATH="$SBX/stubs:$PATH"
}

run_install() { # run_install 包路径 内核 剩余空间KB
  setup
  tar -xzf "$1" -C "$SBX/tmp"
  # 两段式改写路径，避免 /tmp/ 与 /koolshare 互相污染
  sed -e "s#/koolshare#@@K@@#g" -e "s#/tmp/#@@T@@#g" \
      -e "s#/usr/bin/skipd#@@S@@#g" -e "s#/www/#@@W@@#g" \
      "$SBX/tmp/lucky/install.sh" > "$SBX/tmp/lucky/stage1.sh"
  sed -e "s#@@K@@#$SBX/koolshare#g" -e "s#@@T@@#$SBX/tmp/#g" \
      -e "s#@@S@@#$SBX/usr/bin/skipd#g" -e "s#@@W@@#$SBX/www/#g" \
      "$SBX/tmp/lucky/stage1.sh" > "$SBX/tmp/lucky/install_sbx.sh"
  chmod +x "$SBX/tmp/lucky/install_sbx.sh"
  KVER="$2" FAKE_FREE="$3" sh "$SBX/tmp/lucky/install_sbx.sh" > "$SBX/install.log" 2>&1
  echo $?
}

echo "== 用例1：k3 包 + 内核 2.6.36.4（斐讯 K3）=="
rc=$(run_install "$ROOT/MerlinLucky_v2.0.5_k3.tar.gz" "2.6.36.4" 60000)
ck "退出码 0" "$rc" "0"
ck "旧内核已被替换为 ELF 头" "$(head -c 4 "$SBX/koolshare/bin/lucky" | tail -c 3)" "ELF"
ck "新内核 md5 正确" "$(md5sum "$SBX/koolshare/bin/lucky" | cut -d' ' -f1)" "27293b80a6e554ec4f3195c2dfc55ecd"
ck "内核已从包里移走(不重复占空间)" "$(test -f "$SBX/tmp/lucky/bin/lucky" && echo yes || echo no)" "no"
ck "lucky_config.sh 已安装" "$(test -f "$SBX/koolshare/scripts/lucky_config.sh" && echo yes || echo no)" "yes"
ck "开机自启已注册" "$(test -e "$SBX/koolshare/init.d/S110lucky.sh" && echo yes || echo no)" "yes"
ck "dbus lucky_binary=3.10.0" "$(grep -c '^lucky_binary=3.10.0$' "$SBX/state/dbus")" "1"
ck "dbus 插件版本 2.0.5" "$(grep -c '^softcenter_module_lucky_version=2.0.5$' "$SBX/state/dbus")" "1"
ck "日志有空间预检" "$(grep -c '替换后约剩' "$SBX/install.log")" "1"
ck "日志提示安装完毕" "$(grep -c '插件安装完毕' "$SBX/install.log")" "1"
ck "日志出现 K3 机型" "$(grep -c 'K3' "$SBX/install.log")" "1"

echo "== 用例2：armv7 包 + 内核 4.1.52（386 梅林）=="
rc=$(run_install "$ROOT/MerlinLucky_v2.0.5_armv7.tar.gz" "4.1.52" 60000)
ck "退出码 0" "$rc" "0"
ck "新内核 md5 正确" "$(md5sum "$SBX/koolshare/bin/lucky" | cut -d' ' -f1)" "27293b80a6e554ec4f3195c2dfc55ecd"
ck "平台标记为 hnd" "$(tar -xzOf "$ROOT/MerlinLucky_v2.0.5_armv7.tar.gz" lucky/.valid | head -n1)" "hnd"
ck "日志提示安装完毕" "$(grep -c '插件安装完毕' "$SBX/install.log")" "1"

echo "== 用例3：k3 包 .valid 只有 arm384 =="
ck ".valid 行数" "$(tar -xzOf "$ROOT/MerlinLucky_v2.0.5_k3.tar.gz" lucky/.valid | wc -l)" "1"
ck ".valid 内容" "$(tar -xzOf "$ROOT/MerlinLucky_v2.0.5_k3.tar.gz" lucky/.valid | tr -d '\n')" "arm384"

echo "== 用例4：内核 3.2 应拒绝安装 =="
rc=$(run_install "$ROOT/MerlinLucky_v2.0.5_k3.tar.gz" "3.2.0" 60000)
ck "退出码 1" "$rc" "1"
ck "旧内核保持不变" "$(cat "$SBX/koolshare/bin/lucky")" "OLDBIN"
ck "日志提示不能安装" "$(grep -c '不能安装' "$SBX/install.log")" "1"

echo "== 用例5：空间不足（剩 100KB）应保内核中止 =="
rc=$(run_install "$ROOT/MerlinLucky_v2.0.5_k3.tar.gz" "2.6.36.4" 100)
ck "退出码 1" "$rc" "1"
ck "旧内核保持不变" "$(cat "$SBX/koolshare/bin/lucky")" "OLDBIN"
ck "日志提示空间不足" "$(grep -c '空间不足' "$SBX/install.log")" "1"
ck "日志打印占用排行" "$(grep -c '占用排行' "$SBX/install.log")" "1"

echo "== 用例6：安装日志无 CR（模拟路由器）=="
ck "install.log 无 CR" "$(tr -d '\r' < "$SBX/install.log" | wc -c)" "$(wc -c < "$SBX/install.log")"

echo
echo "通过 $pass 项，失败 $fail 项"
[ "$fail" -eq 0 ] || exit 1
