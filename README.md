# Smart MTU Auto Tuner

<p align="center">
  <strong>Automatic Path MTU Discovery & Network MTU Optimization for Linux</strong>
</p>

<p align="center">
  <strong>by amirkateb</strong>
</p>

<p align="center">
  <a href="#english">English</a> •
  <a href="#فارسی">فارسی</a>
</p>

---

Smart MTU Auto Tuner is an interactive Bash utility that automatically discovers the optimal **Path MTU \(PMTU\)** between your Linux server and a destination IPv4 address\.

It uses IPv4 **Don’t Fragment \(DF\)** probes, binary search, and reliability checks to determine the largest packet size that can travel through the path without fragmentation\.

The tool can then apply the discovered MTU temporarily or persistently through **Netplan**, while keeping backups and providing an easy restore option\.

---

## Quick Install

Install the latest version directly from GitHub:

```bash
sudo curl -fsSL https://raw.githubusercontent.com/amirkateb/mtu-tuner/main/mtu-tuner.sh -o /usr/local/bin/mtu-tuner \
&& sudo chmod +x /usr/local/bin/mtu-tuner \
&& sudo mtu-tuner
```

After installation, run it anytime with:

```bash
sudo mtu-tuner
```

### Run without installing

```bash
curl -fsSL https://raw.githubusercontent.com/amirkateb/mtu-tuner/main/mtu-tuner.sh | sudo bash
```

> For security-sensitive environments, download and inspect the script before executing it.

---

# English

## Why MTU Matters

MTU stands for **Maximum Transmission Unit** and determines the largest IP packet that can be transmitted through a network interface without fragmentation\.

A mismatched MTU can cause problems such as:

- Slow websites
- Unstable VPN or proxy connections
- Slow image and video loading
- Stalled downloads
- Poor performance on CDN\-based services
- Packet fragmentation
- Path MTU black holes
- Unexpected TCP performance degradation

These problems can become more noticeable on VPS networks, VPNs, tunnels, proxies, VLESS/Xray chains, WireGuard links, or networks with non\-standard MTUs\.

Smart MTU Auto Tuner helps detect the actual usable Path MTU instead of relying on guesses\.

---

## Features

- Automatic outgoing network interface detection
- IPv4 Path MTU discovery
- DF \(`Don't Fragment`\) packet testing
- Binary search for fast MTU discovery
- Multi\-packet reliability verification
- Automatic TCP MSS calculation
- Temporary MTU configuration
- Persistent MTU configuration through Netplan
- Separate Netplan override file
- Automatic Netplan validation
- Configuration backups
- Restore original configuration
- Network diagnostics
- Current MTU and route information
- Interactive terminal menu
- Colored terminal interface
- Automatic IPv4 address validation
- Root privilege verification
- Dependency checks

---

## Interactive Menu

```text
╔══════════════════════════════════════════════════════════╗
║                                                          ║
║                 SMART MTU AUTO TUNER                     ║
║                                                          ║
║                     by amirkateb                         ║
║                                                          ║
╚══════════════════════════════════════════════════════════╝

Select an option:

  [1] Full Automatic Optimization
  [2] Find Best Path MTU
  [3] Apply Temporary MTU
  [4] Show Current MTU Status
  [5] Network Diagnostics
  [6] Restore Original Configuration

  [0] Exit
```

---

## Recommended Usage

For most users, select:

```text
[1] Full Automatic Optimization
```

Then enter the destination IPv4 address you want to test\.

Example using a documentation\-only IP address:

```text
Enter destination IPv4 address: 203.0.113.10
```

> `203.0.113.0/24`, `198.51.100.0/24`, and `192.0.2.0/24` are reserved for documentation. Replace the example with your real destination IP when using the tool.

The tool will:

1. Detect the network interface used to reach the destination\.
2. Read the current interface MTU\.
3. Verify connectivity\.
4. Send IPv4 packets with the DF flag enabled\.
5. Search for the maximum usable MTU\.
6. Verify the discovered value using multiple packets\.
7. Calculate the corresponding TCP MSS\.
8. Offer to apply the new MTU temporarily\.
9. Verify connectivity after applying it\.
10. Offer to save the MTU permanently using Netplan\.

---

## Example Result

A result may look similar to:

```text
Destination        : 203.0.113.10
Interface          : eth0
Current MTU        : 1500
Discovered MTU     : 1396
IPv4 TCP MSS       : 1356
ICMP payload       : 1368
```

For IPv4 ICMP testing:

```text
MTU = ICMP Payload + 28
```

Example:

```text
1368 + 28 = 1396
```

For a standard IPv4 TCP connection:

```text
TCP MSS = MTU - 40
```

Therefore:

```text
1396 - 40 = 1356
```

---

## Installation Methods

### Method 1 — Direct installation

```bash
sudo curl -fsSL https://raw.githubusercontent.com/amirkateb/mtu-tuner/main/mtu-tuner.sh -o /usr/local/bin/mtu-tuner
sudo chmod +x /usr/local/bin/mtu-tuner
sudo mtu-tuner
```

After installation:

```bash
sudo mtu-tuner
```

### Method 2 — Clone the repository

```bash
git clone https://github.com/amirkateb/mtu-tuner.git
cd mtu-tuner
chmod +x mtu-tuner.sh
sudo ./mtu-tuner.sh
```

### Method 3 — Run directly

```bash
curl -fsSL https://raw.githubusercontent.com/amirkateb/mtu-tuner/main/mtu-tuner.sh | sudo bash
```

---

## Requirements

The script requires standard Linux networking utilities including:

```text
bash
ping
ip
grep
awk
sed
cp
date
mkdir
netplan
```

Root privileges are required because changing interface MTU and applying Netplan configuration require administrative access\.

Persistent configuration currently requires **Netplan**\.

MTU discovery also requires the selected destination to respond to ICMP Echo requests\.

---

## How Path MTU Discovery Works

The script uses IPv4 ICMP packets with the **Don’t Fragment** flag\.

Conceptually, it performs tests similar to:

```bash
ping -4 -M do -s PAYLOAD DESTINATION_IP
```

It uses a **binary search** to quickly narrow down the largest usable MTU, then performs additional verification to make sure the candidate value is stable\.

---

## Temporary MTU

You can test a discovered MTU without saving it permanently\.

Example:

```bash
ip link set dev eth0 mtu 1396
```

A temporary MTU change normally disappears when the network interface is recreated or the system is rebooted\.

The tool automatically verifies connectivity after applying a temporary MTU\.

---

## Persistent MTU

When persistent configuration is selected, Smart MTU Auto Tuner creates:

```text
/etc/netplan/99-mtu-tuner.yaml
```

Example generated configuration:

```yaml
network:
  version: 2
  ethernets:
    eth0:
      mtu: 1396
```

Before applying the configuration, the tool validates Netplan with:

```bash
netplan generate
```

---

## Backups

Netplan backups are stored under:

```text
/root/mtu-tuner-backups/
```

---

## Restore Original Configuration

Select:

```text
[6] Restore Original Configuration
```

The tool removes the MTU override created by Smart MTU Auto Tuner and reapplies the original Netplan configuration\.

---

## Network Diagnostics

The built\-in diagnostics mode can show:

- Selected destination
- Outgoing interface
- Current interface MTU
- IPv4 route
- Standard ping results
- MTU probe results

Select:

```text
[5] Network Diagnostics
```

---

## Choosing a Destination IP

For accurate results, use an IP address that represents the actual path you want to optimize\.

Examples:

- Your upstream VPS
- Your VPN server
- Your proxy server
- Your VLESS/Xray server
- A remote gateway
- A frequently accessed destination

For multi\-server infrastructures, test every important segment separately\.

Example:

```text
Client
   ↓
Server A
   ↓
Server B
   ↓
Foreign Server
```

You may want to independently test:

```text
Server A → Server B
Server B → Foreign Server
```

because each network path may have a different MTU\.

---

## Important Notes

### ICMP must be available

The destination must respond to ICMP Echo requests\. If ICMP is blocked, the script cannot reliably discover Path MTU using its current method\.

### The optimal MTU is path\-specific

The discovered MTU applies to the path between the current server and the destination IP\. Another destination may have a different Path MTU\.

### Lower is not always better

The goal is not to find the lowest possible MTU\. The goal is to find the **largest stable MTU that the entire path can carry without fragmentation**\.

### Remote servers

Changing MTU on a remote server can temporarily affect connectivity\. Use network configuration changes carefully on production systems\.

---

## Remove the Installed Command

If installed under `/usr/local/bin`:

```bash
sudo rm -f /usr/local/bin/mtu-tuner
```

If a persistent MTU was configured, use **Restore Original Configuration** before removing the script\.

---

## Update

```bash
sudo curl -fsSL https://raw.githubusercontent.com/amirkateb/mtu-tuner/main/mtu-tuner.sh -o /usr/local/bin/mtu-tuner
sudo chmod +x /usr/local/bin/mtu-tuner
```

Then:

```bash
sudo mtu-tuner
```

---

## Repository

```text
https://github.com/amirkateb/mtu-tuner
```

## Author

**Amir Kateb**

```text
https://github.com/amirkateb
```

---

# فارسی

<div dir="rtl">

## معرفی

**Smart MTU Auto Tuner** یک ابزار تعاملی Bash برای لینوکس است که بهترین **Path MTU** بین سرور و یک IP مقصد را به‌صورت خودکار پیدا می‌کند\.

این ابزار با ارسال بسته‌های IPv4 همراه با پرچم **Don’t Fragment \(DF\)** و استفاده از الگوریتم **Binary Search**، بزرگ‌ترین MTU قابل عبور از مسیر را پیدا می‌کند\.

پس از پیدا شدن مقدار مناسب، برنامه می‌تواند MTU را ابتدا به‌صورت موقت اعمال و آزمایش کند و در صورت تأیید کاربر، آن را از طریق Netplan به‌صورت دائمی تنظیم کند\.

---

## نصب سریع

برای نصب مستقیم آخرین نسخه از GitHub:

</div>

```bash
sudo curl -fsSL https://raw.githubusercontent.com/amirkateb/mtu-tuner/main/mtu-tuner.sh -o /usr/local/bin/mtu-tuner \
&& sudo chmod +x /usr/local/bin/mtu-tuner \
&& sudo mtu-tuner
```

<div dir="rtl">

بعد از نصب، هر زمان بخواهید می‌توانید برنامه را با دستور زیر اجرا کنید:

</div>

```bash
sudo mtu-tuner
```

<div dir="rtl">

### اجرای مستقیم بدون نصب

</div>

```bash
curl -fsSL https://raw.githubusercontent.com/amirkateb/mtu-tuner/main/mtu-tuner.sh | sudo bash
```

---

<div dir="rtl">

## چرا MTU اهمیت دارد؟

MTU یا **Maximum Transmission Unit** مشخص می‌کند بزرگ‌ترین بسته IP قابل ارسال از یک رابط شبکه بدون Fragment شدن چقدر است\.

تنظیم نامناسب MTU می‌تواند باعث موارد زیر شود:

- کند شدن وب‌سایت‌ها
- ناپایداری VPN و Proxy
- کند شدن تصاویر و ویدیوها
- توقف یا Stall در دانلودها
- مشکل در سرویس‌های مبتنی بر CDN
- Fragment شدن بسته‌ها
- Path MTU Black Hole
- افت سرعت TCP
- ناپایداری تونل‌ها و مسیرهای چندسروره

این مسئله مخصوصاً در VPS، VPN، WireGuard، Xray، VLESS، Proxy و مسیرهای چندمرحله‌ای اهمیت بیشتری پیدا می‌کند\.

---

## قابلیت‌ها

- تشخیص خودکار Network Interface
- پیدا کردن Path MTU در IPv4
- استفاده از بسته‌های DF
- Binary Search برای پیدا کردن سریع MTU
- بررسی پایداری نتیجه با چند Packet
- محاسبه TCP MSS
- اعمال موقت MTU
- اعمال دائمی MTU با Netplan
- ساخت Netplan Override جداگانه
- اعتبارسنجی تنظیمات قبل از اعمال
- تهیه Backup
- امکان Restore
- Network Diagnostics
- نمایش Route و MTU فعلی
- منوی تعاملی و رنگی
- اعتبارسنجی IPv4
- بررسی دسترسی Root
- بررسی Dependencyها

---

## منوی برنامه

</div>

```text
╔══════════════════════════════════════════════════════════╗
║                                                          ║
║                 SMART MTU AUTO TUNER                     ║
║                                                          ║
║                     by amirkateb                         ║
║                                                          ║
╚══════════════════════════════════════════════════════════╝

Select an option:

  [1] Full Automatic Optimization
  [2] Find Best Path MTU
  [3] Apply Temporary MTU
  [4] Show Current MTU Status
  [5] Network Diagnostics
  [6] Restore Original Configuration

  [0] Exit
```

<div dir="rtl">

برای بیشتر کاربران گزینه زیر مناسب است:

</div>

```text
[1] Full Automatic Optimization
```

<div dir="rtl">

سپس IP مقصد واقعی خودتان را وارد کنید\.

نمونه زیر فقط از یک IP رزروشده مخصوص مستندات استفاده می‌کند:

</div>

```text
Enter destination IPv4 address: 203.0.113.10
```

<div dir="rtl">

> رنج‌های `203.0.113.0/24`، `198.51.100.0/24` و `192.0.2.0/24` برای مثال‌ها و مستندات رزرو شده‌اند. هنگام استفاده واقعی، IP مقصد خودتان را وارد کنید.

برنامه:

1. Interface مورد استفاده برای رسیدن به مقصد را پیدا می‌کند\.
2. MTU فعلی را تشخیص می‌دهد\.
3. ارتباط با مقصد را بررسی می‌کند\.
4. بسته‌های IPv4 با DF فعال ارسال می‌کند\.
5. بیشترین MTU قابل عبور را پیدا می‌کند\.
6. نتیجه را با چند Packet دوباره بررسی می‌کند\.
7. TCP MSS را محاسبه می‌کند\.
8. پیشنهاد اعمال موقت MTU را می‌دهد\.
9. بعد از اعمال، ارتباط را دوباره بررسی می‌کند\.
10. در صورت تأیید، مقدار را با Netplan دائمی می‌کند\.

---

## نمونه نتیجه

</div>

```text
Destination        : 203.0.113.10
Interface          : eth0
Current MTU        : 1500
Discovered MTU     : 1396
IPv4 TCP MSS       : 1356
ICMP payload       : 1368
```

<div dir="rtl">

برای IPv4 و ICMP:

</div>

```text
MTU = ICMP Payload + 28
```

<div dir="rtl">

مثال:

</div>

```text
1368 + 28 = 1396
```

<div dir="rtl">

برای TCP معمولی در IPv4:

</div>

```text
TCP MSS = MTU - 40
```

---

<div dir="rtl">

## روش‌های نصب

### روش اول — نصب مستقیم

</div>

```bash
sudo curl -fsSL https://raw.githubusercontent.com/amirkateb/mtu-tuner/main/mtu-tuner.sh -o /usr/local/bin/mtu-tuner
sudo chmod +x /usr/local/bin/mtu-tuner
sudo mtu-tuner
```

<div dir="rtl">

پس از نصب:

</div>

```bash
sudo mtu-tuner
```

<div dir="rtl">

### روش دوم — Clone کردن Repository

</div>

```bash
git clone https://github.com/amirkateb/mtu-tuner.git
cd mtu-tuner
chmod +x mtu-tuner.sh
sudo ./mtu-tuner.sh
```

<div dir="rtl">

### روش سوم — اجرای مستقیم

</div>

```bash
curl -fsSL https://raw.githubusercontent.com/amirkateb/mtu-tuner/main/mtu-tuner.sh | sudo bash
```

---

<div dir="rtl">

## پیش‌نیازها

</div>

```text
bash
ping
ip
grep
awk
sed
cp
date
mkdir
netplan
```

<div dir="rtl">

برنامه برای تغییر MTU و اعمال Netplan به دسترسی **root** نیاز دارد\.

ذخیره دائمی تنظیمات در نسخه فعلی نیازمند **Netplan** است\.

همچنین مقصد باید به ICMP Echo پاسخ بدهد تا Path MTU به‌درستی قابل تشخیص باشد\.

---

## تنظیم دائمی

هنگام انتخاب تنظیم دائمی، برنامه فایل زیر را ایجاد می‌کند:

</div>

```text
/etc/netplan/99-mtu-tuner.yaml
```

<div dir="rtl">

نمونه:

</div>

```yaml
network:
  version: 2
  ethernets:
    eth0:
      mtu: 1396
```

<div dir="rtl">

قبل از اعمال تنظیمات، برنامه Netplan را اعتبارسنجی می‌کند\.

---

## Backup

نسخه‌های پشتیبان Netplan در مسیر زیر ذخیره می‌شوند:

</div>

```text
/root/mtu-tuner-backups/
```

---

<div dir="rtl">

## بازگرداندن تنظیمات

گزینه زیر را انتخاب کنید:

</div>

```text
[6] Restore Original Configuration
```

<div dir="rtl">

برنامه Override ایجادشده توسط MTU Tuner را حذف می‌کند و تنظیمات اصلی Netplan را دوباره اعمال می‌کند\.

---

## انتخاب IP مناسب

بهتر است IP مقصدی را انتخاب کنید که مسیر واقعی موردنظر شما را نمایندگی کند؛ مثلاً:

- VPS بعدی در زنجیره
- VPN Server
- Proxy Server
- VLESS/Xray Server
- Remote Gateway
- مقصدی که ترافیک شما واقعاً از مسیر آن عبور می‌کند

اگر ساختار چندسروره دارید:

</div>

```text
Client
   ↓
Server A
   ↓
Server B
   ↓
Foreign Server
```

<div dir="rtl">

بهتر است مسیرها را جداگانه آزمایش کنید:

</div>

```text
Server A → Server B
Server B → Foreign Server
```

<div dir="rtl">

زیرا Path MTU هر مسیر ممکن است متفاوت باشد\.

---

## نکات مهم

### MTU کمتر همیشه بهتر نیست

هدف ابزار پیدا کردن کمترین MTU نیست؛ هدف پیدا کردن **بزرگ‌ترین MTU پایدار و قابل عبور بدون Fragmentation** است\.

### نتیجه وابسته به مسیر است

MTU پیدا شده مربوط به مسیر بین سرور فعلی و IP مقصد است و مقصد دیگری ممکن است Path MTU متفاوتی داشته باشد\.

### ICMP

اگر ICMP توسط مقصد یا شبکه مسدود باشد، ابزار نمی‌تواند با روش فعلی Path MTU را به‌درستی پیدا کند\.

### سرورهای Remote

تغییر MTU می‌تواند روی ارتباط شبکه سرور تأثیر بگذارد\. روی سیستم‌های Production تغییرات شبکه را با دقت انجام دهید\.

---

## حذف برنامه

</div>

```bash
sudo rm -f /usr/local/bin/mtu-tuner
```

<div dir="rtl">

اگر MTU را دائمی کرده‌اید، بهتر است پیش از حذف از گزینه **Restore Original Configuration** استفاده کنید\.

---

## به‌روزرسانی

</div>

```bash
sudo curl -fsSL https://raw.githubusercontent.com/amirkateb/mtu-tuner/main/mtu-tuner.sh -o /usr/local/bin/mtu-tuner
sudo chmod +x /usr/local/bin/mtu-tuner
```

<div dir="rtl">

سپس:

</div>

```bash
sudo mtu-tuner
```

---

<div dir="rtl">

## سازنده

**Amir Kateb**

GitHub:

</div>

```text
https://github.com/amirkateb
```

<div dir="rtl">

Repository:

</div>

```text
https://github.com/amirkateb/mtu-tuner
```

---

<p align="center">
  Made with ❤️ for Linux networking
</p>
