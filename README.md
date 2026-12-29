# 家庭宽带日志 Home Broadband Log

记录自己家宽带的质量随时间怎么变：下载/上传速度、延迟、抖动、
丢包、DNS 响应，定时测量存成 CSV，一键生成一页纸 HTML 报告，
带晚高峰 vs 非高峰对比和速度曲线。

Record your home broadband quality over time — throughput, latency,
jitter, loss, DNS — and turn the log into a one-page report with an
evening-peak comparison. Handy for understanding your own network,
and for showing concrete numbers when you talk to ISP support.

## 网页版（零安装）Web version

**https://shajiasz.github.io/home-broadband-log/**

打开点「开始测速」就行：下载/上传/延迟/抖动，自动记录历史，
生成晚高峰 vs 非高峰对比报告，可导出 CSV（与 Python 版互通）、
打印报告。记录只存在浏览器里。

网页版测速服务器为 Cloudflare 边缘节点，国内结果可能低于套餐，
重点看同一方式不同时段的趋势。需要无人值守长期定时记录，
用下面的 Python 版。

## Python 版使用方法 Usage

需要 Python 3.9+，零依赖。

```bash
# 测一次（备注写清测试条件，报告才有说服力）
python3 broadband_log.py measure --note "有线"
python3 broadband_log.py measure --note "WiFi 5G 晚高峰"

# 定时记录：每 30 分钟一次（最低间隔 5 分钟，Ctrl+C 停止）
python3 broadband_log.py watch --every 30 --note "小主机有线"

# 生成报告（--plan 是你的套餐速度 Mbps）
python3 broadband_log.py report --plan 300
python3 broadband_log.py summary --plan 300
```

先看效果：仓库带了一份示例日志（合成数据，已标注）：

```bash
python3 broadband_log.py --log examples/sample-log.csv summary --plan 300
```

输出类似：

```text
共 6 次测量
下载速度中位数 226.3 Mbps（最低 141.8，最高 295.7）
晚高峰（19–24 点，3 次）中位数 158.6 Mbps，非高峰 291.3 Mbps
延迟中位数 24.9 ms，最大丢包 6.7%
低于套餐速度 80%（240 Mbps）的测量占 50.0%
```

## Mbps 和 MB/s 的区别

运营商的套餐速度是 Mbps（小 b，兆比特每秒），下载软件显示的是
MB/s（大 B，兆字节每秒），1 字节 = 8 比特，换算除以 8：
1000 Mbps = 125 MB/s，300 Mbps = 37.5 MB/s。
300M 宽带下载看到 30 多 MB/s 是正常的，不是被偷速度。

## 怎么测才准 How to measure well

- **有线优先**：WiFi 测到的是无线质量，不完全是宽带质量；报告备注里写清
- **固定一台设备**：比如闲置小主机插网线常驻 `watch`，数据才可比
- **看趋势不看单次**：单次测速受服务器距离、家里同时上网设备影响；
  连续几天的晚高峰中位数才说明问题
- **间隔合理**：30 分钟一次足够，不要高频刷测速服务器

## 定位说明 Scope

这是一个记录自家网络的仪表盘：只测自己的宽带，不扫描他人网络，
不自动投诉，不绕过任何限制。报告不包含账号、地址或公网 IP，
分享前请自行检查备注内容。测速结果不代表运营商承诺值。

This tool only measures your own connection, at a reasonable
interval. It does not scan other networks, file complaints, or
bypass any restrictions.

## 测试 Tests

```bash
python3 -m unittest discover -s tests
```

## License

MIT — see [LICENSE](LICENSE).

## 更新日志 Changelog

- **v0.2.2** — 报告顶部醒目结论：推测宽带档位；填了套餐则直接判定
  健康 / 偏低 / 明显偏低，给用户心理对比和预期。
- **v0.2.1** — 网页版增加 Mbps 与 MB/s（小 b / 大 B）说明和实时换算。
- **v0.2.0** — 网页版上线：零安装点一下测速，历史记录、晚高峰
  对比报告、CSV 导入导出（与 Python 版互通）。
- **v0.1.0** — Python 版首版：measure / watch / report / summary。
