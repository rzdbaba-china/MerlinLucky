# Lucky

## 是什么？
`运行于ARM KoolCenter软件中心的，一款由Golang写的集合了 端口转发 / DDNS / Web服务 / Stun内网穿透 / 网络唤醒 / 计划任务 / ACME自动证书 / 网络存储 等功能的强大网络工具。`

## 二进制项目地址
https://github.com/gdy666/lucky


## 机型支持

在asuswrt为基础的固件上，插件目前支持HND和MTK和QCA架构的路由器；armv7l 的 armsoft 机型（如斐讯 K3 刷梅林 384/386）也在支持范围内。

## 安装包怎么选

每次发版都会同时产出两个安装包，内容完全一致，只有 `.valid`（软件中心的平台白名单）不同：

| 机型 | 安装包 | `.valid` |
| --- | --- | --- |
| 386 梅林 armv7（hnd / qca / mtk / ipq32 / ipq64，如 AX88U、AX86U、AX3000 等） | `MerlinLucky_v<版本>_armv7.tar.gz` | `hnd` `qca` `mtk` `ipq32` `ipq64` |
| 斐讯 K3 等 armsoft 384/386（armv7l，内核 2.6.x） | `MerlinLucky_v<版本>_k3.tar.gz` | `arm384` |

两个包用同一个 `install.sh`，它同时接受 4.1+ 与 2.6.x 内核；k3 包的 md5 见 Release 里的 `md5sum.txt`（离线安装不做 md5 校验，不影响安装）。

## 本地打包

```bash
python3 build.py --version 2.0.5     # 出两个包，并回写 config.json.js 的 version/md5、lucky/version
python3 build.py --check             # 只校验已有的包（结构 / CRLF / 执行位 / md5）
```

打 tag（`v2.0.5`）后 CI 会用同一个脚本出两个包并自动建 Release。脚本打包时会把文本文件强制转成 LF，所以 Windows 工作区的 `core.autocrlf=true` 不会再污染安装包。


---
## 使用技巧

#### 1.使用Lucky自签SSL证书并注入路由器 (固件版本388.4之后，该方法失效)

![image](https://github.com/user-attachments/assets/9b1a992d-418a-4b6d-a8dd-46433886062d)
![image](https://github.com/user-attachments/assets/feb70855-7fc8-4f2a-a939-58eba3a5637d)

备注：`CF`

映射路径：`/koolshare/configs/lucky/ca`

触发脚本：
```
cp /koolshare/configs/lucky/ca/CF.crt /tmp/etc/cert.crt
cp /koolshare/configs/lucky/ca/CF.crt /tmp/etc/cert.pem
cp /koolshare/configs/lucky/ca/CF.key /tmp/etc/key.pem
cat /tmp/etc/key.pem /tmp/etc/cert.pem > /tmp/etc/server.pem
chmod 640 /tmp/etc/key.pem
tar -C / -czf /jffs/cert.tgz etc/cert.pem etc/key.pem
service restart_httpd
local aicloud_enable=$(nvram get aicloud_enable)
if [ "${aicloud_enable}" == "1" ];then
	service restart_webdav
fi
```


## 自测

```bash
sh tests/selftest_install.sh          # 沙盒里把两个包各装一遍（不碰真实系统）
python3 build.py --check              # 校验已有安装包：结构 / CRLF / 执行位 / md5
```

selftest 用假的 /koolshare、假的 uname/nvram/dbus/df 跑真实 install.sh，覆盖：k3 包 + 内核 2.6.36 正常安装、armv7 包 + 内核 4.1 正常安装、内核 3.2 拒绝安装、空间不足时保留旧内核中止（共 25 项断言）。
