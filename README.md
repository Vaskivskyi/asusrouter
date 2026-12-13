<!-- This file is generated from `readme/` by `scripts/build_readme.py`. Do not edit it directly. -->

[![GitHub Release](https://img.shields.io/github/release/Vaskivskyi/asusrouter.svg?style=for-the-badge&color=blue)](https://github.com/Vaskivskyi/asusrouter/releases) [![License](https://img.shields.io/github/license/Vaskivskyi/asusrouter.svg?style=for-the-badge&color=yellow)](https://github.com/Vaskivskyi/asusrouter/blob/main/LICENSE)<br/>
![Downloads](https://img.shields.io/pypi/dm/asusrouter?style=for-the-badge&color=blue) ![Commit activity](https://img.shields.io/github/commit-activity/m/vaskivskyi/asusrouter.svg?style=for-the-badge&color=yellow)

<div align="center">

![AsusRouter](https://asusrouter.vaskivskyi.com/logo-small.svg)

</div>

[![Buy Me A Coffee](https://asusrouter.vaskivskyi.com/BuyMeACoffee-badge.png)](https://www.buymeacoffee.com/vaskivskyi) | [📑 Changelog](https://asusrouter.vaskivskyi.com/changelog/library/) | [📖 Documentation](https://asusrouter.vaskivskyi.com/library/) | [⭐️ Star AsusRouter](https://github.com/Vaskivskyi/asusrouter) | [⭐️ Home Assistant integration](https://github.com/Vaskivskyi/ha-asusrouter)

## AsusRouter

**AsusRouter** is the Python library of the AsusRouter project to monitor and control your network devices running ASUSWRT: stock firmware, [ASUSWRT-Merlin](https://www.asuswrt-merlin.net/) or [Gnuton](https://gnuton.asuswrt-merlin.net/). It is asynchronous and talks directly to the device API, the same way the ASUS Router mobile app does. Everything stays local; no cloud account is needed

- Monitoring: system status, clients, WAN, WiFi, ports, traffic, VPN, log and more
- Control: LEDs, WiFi networks, VPN, port forwarding, parental control, DDNS, reboot and more
- AiMesh: data of the router and its nodes from one instance
- Security levels for sensitive data
- Diagnostics: raw dumps and self-test reports

The library powers the [AsusRouter integration](https://github.com/Vaskivskyi/ha-asusrouter) for Home Assistant and the AsusWRT integration of Home Assistant core

## Installation

AsusRouter requires Python 3.11 or newer. Install the latest release from PyPI:

```
pip install asusrouter
```

## Usage

Once installed, you can import the `AsusRouter` class and connect to your device. The example below uses the async context manager, which connects on entry and cleans up on exit. Only `hostname`, `username` and `password` are required

```python
import asyncio

from asusrouter import AsusRouter
from asusrouter.modules.system_status import ARSystemStatusSourceUniversal


async def main() -> None:
    router = AsusRouter(
        hostname="router.my.address",  # required, both IP and URL supported
        username="admin",              # required
        password="password",           # required
        use_ssl=True,                  # optional
    )

    # Connects on enter, disconnects and closes the session on exit
    async with router:
        # Fetch data from the device
        data = await router.async_fetch_data(ARSystemStatusSourceUniversal)
        print(data)


asyncio.run(main())
```

Each data domain (system status, clients, network, WiFi, ...) exposes its own source object under `asusrouter.modules.*`. Pass one, or a list of them, to `async_fetch_data`

To change something on the device, build the matching action object and pass it to `async_run_action`. For example, to turn the LED off:

```python
from asusrouter.modules.led import ARLedAction

async with router:
    await router.async_run_action(ARLedAction(state=False))
```

See the [documentation](https://asusrouter.vaskivskyi.com) for the full list of sources and actions

## Supported devices

AsusRouter supports virtually every ASUSWRT-powered device. The list below is based on reports from users: other devices with compatible firmware should work as well. Each model links to its page; the **find it** links point to Amazon[^amazon]

> [!WARNING]
> Version `388.10` of ASUSWRT-Merlin is not supported: its web server crashes. Use `388.10_2` or newer, or `388.9_2` or older

<details>
<summary><b>WiFi 7 | 802.11be</b> — 17 devices</summary>

**💚 Confirmed:** [GT-BE19000](https://asusrouter.vaskivskyi.com/devices/GT-BE19000/) ([find it](https://amzn.to/3yGFU7U)), [GT-BE19000AI](https://asusrouter.vaskivskyi.com/devices/GT-BE19000AI/) ([find it](https://link.amazon/B06bdKVg1)), [GT-BE98](https://asusrouter.vaskivskyi.com/devices/GT-BE98/) ([find it](https://amzn.to/3vGztgz)), [GT-BE98 Pro](https://asusrouter.vaskivskyi.com/devices/GT-BE98Pro/) ([find it](https://amzn.to/3uoSjeR)), [RP-BE58](https://asusrouter.vaskivskyi.com/devices/RP-BE58/) ([find it](https://link.amazon/B072yJDk3)), [RT-BE58U](https://asusrouter.vaskivskyi.com/devices/RT-BE58U/) ([find it](https://amzn.to/4bHsdo4)), [RT-BE58U V2](https://asusrouter.vaskivskyi.com/devices/RT-BE58UV2/) ([find it](https://link.amazon/B0iIHkyOP)), [RT-BE88U](https://asusrouter.vaskivskyi.com/devices/RT-BE88U/) ([find it](https://amzn.to/3TAGCKY)), [RT-BE92U](https://asusrouter.vaskivskyi.com/devices/RT-BE92U/) ([find it](https://amzn.to/4c1E8gg)), [TUF-BE6500](https://asusrouter.vaskivskyi.com/devices/TUF-BE6500/) ([find it](https://amzn.to/3X3Xltv)), [TUF-BE9400](https://asusrouter.vaskivskyi.com/devices/TUF-BE9400/) ([find it](https://link.amazon/B0aKXmffe)), [ZenWiFi BD4](https://asusrouter.vaskivskyi.com/devices/ZenWiFiBD4/) ([find it](https://amzn.to/3Kfulr1)), [ZenWiFi BQ16](https://asusrouter.vaskivskyi.com/devices/ZenWiFiBQ16/) ([find it](https://amzn.to/4bgVvdo)), [ZenWiFi BQ16 Pro](https://asusrouter.vaskivskyi.com/devices/ZenWiFiBQ16Pro/) ([find it](https://amzn.to/3MNcw48)), [ZenWiFi BT10](https://asusrouter.vaskivskyi.com/devices/ZenWiFiBT10/) ([find it](https://amzn.to/48F5wiB))

**💛 Expected to work:** [RT-BE96U](https://asusrouter.vaskivskyi.com/devices/RT-BE96U/) ([find it](https://amzn.to/3vJu8oD)), [TUF-BE3600](https://asusrouter.vaskivskyi.com/devices/TUF-BE3600/) ([find it](https://amzn.to/3VhHoyt))

</details>

<details>
<summary><b>WiFi 6e | 802.11axe</b> — 6 devices</summary>

**💚 Confirmed:** [GT-AXE16000](https://asusrouter.vaskivskyi.com/devices/GT-AXE16000/) ([find it](https://amzn.to/3vObLyZ)), [RT-AXE7800](https://asusrouter.vaskivskyi.com/devices/RT-AXE7800/) ([find it](https://amzn.to/3jUr2LU)), [ZenWiFi ET8](https://asusrouter.vaskivskyi.com/devices/ZenWiFiET8/) ([find it](https://amzn.to/3Iks0La)), [ZenWiFi Pro ET12](https://asusrouter.vaskivskyi.com/devices/ZenWiFiProET12/) ([find it](https://amzn.to/3GTz68P))

**💛 Expected to work:** [GT-AXE11000](https://asusrouter.vaskivskyi.com/devices/GT-AXE11000/) ([find it](https://amzn.to/3Gotj9R)), [ZenWiFi ET9](https://asusrouter.vaskivskyi.com/devices/ZenWiFiET9/) ([find it](https://amzn.to/3RbMKJa))

</details>

<details>
<summary><b>WiFi 6 | 802.11ax</b> — 44 devices</summary>

**💚 Confirmed:** [DSL-AX82U](https://asusrouter.vaskivskyi.com/devices/DSL-AX82U/) ([find it](https://amzn.to/3G87vyR)), [GT-AX11000](https://asusrouter.vaskivskyi.com/devices/GT-AX11000/) ([find it](https://amzn.to/3WDzOMT)), [GT-AX11000 Pro](https://asusrouter.vaskivskyi.com/devices/GT-AX11000Pro/) ([find it](https://amzn.to/3VUNbHl)), [GT-AX6000](https://asusrouter.vaskivskyi.com/devices/GT-AX6000/) ([find it](https://amzn.to/3GrKHKG)), [GT6](https://asusrouter.vaskivskyi.com/devices/GT6/) ([find it](https://amzn.to/3GmPCfR)), [RP-AX56](https://asusrouter.vaskivskyi.com/devices/RP-AX56/) ([find it](https://amzn.to/3MpZSY8)), [RP-AX58](https://asusrouter.vaskivskyi.com/devices/RP-AX58/) ([find it](https://link.amazon/B07k1HELx)), [RT-AX3000](https://asusrouter.vaskivskyi.com/devices/RT-AX3000/) ([find it](https://link.amazon/B08zIwJsu)), [RT-AX53U](https://asusrouter.vaskivskyi.com/devices/RT-AX53U/) ([find it](https://amzn.to/49jEgqO)), [RT-AX54HP](https://asusrouter.vaskivskyi.com/devices/RT-AX54HP/) ([find it](https://link.amazon/B0anLgL4f)), [RT-AX55](https://asusrouter.vaskivskyi.com/devices/RT-AX55/) ([find it](https://amzn.to/3Z2ath5)), [RT-AX56U](https://asusrouter.vaskivskyi.com/devices/RT-AX56U/) ([find it](https://amzn.to/3vrIeuz)), [RT-AX56U V2](https://asusrouter.vaskivskyi.com/devices/RT-AX56UV2/) ([find it](https://link.amazon/B00FLvbF3)), [RT-AX58U](https://asusrouter.vaskivskyi.com/devices/RT-AX58U/) ([find it](https://amzn.to/3jHri0L)), [RT-AX68U](https://asusrouter.vaskivskyi.com/devices/RT-AX68U/) ([find it](https://amzn.to/3WzRwk5)), [RT-AX82U](https://asusrouter.vaskivskyi.com/devices/RT-AX82U/) ([find it](https://amzn.to/3Gv2Bxi)), [RT-AX86S](https://asusrouter.vaskivskyi.com/devices/RT-AX86S/) ([find it](https://amzn.to/3GuKac5)), [RT-AX86U](https://asusrouter.vaskivskyi.com/devices/RT-AX86U/) ([find it](https://amzn.to/3WCBcPO)), [RT-AX86U Pro](https://asusrouter.vaskivskyi.com/devices/RT-AX86UPro/) ([find it](https://amzn.to/3ZDM41T)), [RT-AX88U](https://asusrouter.vaskivskyi.com/devices/RT-AX88U/) ([find it](https://amzn.to/3i2VfYu)), [RT-AX88U Pro](https://asusrouter.vaskivskyi.com/devices/RT-AX88UPro/) ([find it](https://amzn.to/3QNDpFZ)), [RT-AX89X](https://asusrouter.vaskivskyi.com/devices/RT-AX89X/) ([find it](https://amzn.to/3i55b3S)), [RT-AX92U](https://asusrouter.vaskivskyi.com/devices/RT-AX92U/) ([find it](https://amzn.to/3jJJgzt)), [TUF-AX3000 V2](https://asusrouter.vaskivskyi.com/devices/TUF-AX3000V2/) ([find it](https://amzn.to/3QzzD4C)), [TUF-AX5400](https://asusrouter.vaskivskyi.com/devices/TUF-AX5400/) ([find it](https://amzn.to/3hXgzyQ)), [TUF-AX6000](https://asusrouter.vaskivskyi.com/devices/TUF-AX6000/) ([find it](https://amzn.to/3CXqxaG)), [ZenWiFi AX (XT8)](<https://asusrouter.vaskivskyi.com/devices/ZenWiFiAX(XT8)/>) ([find it](https://amzn.to/3GuvY2L)), [ZenWiFi AX Hybrid (XP4)](<https://asusrouter.vaskivskyi.com/devices/ZenWiFiAXHybrid(XP4)/>) ([find it](https://amzn.to/3Itxnbb)), [ZenWiFi AX Mini (XD4)](<https://asusrouter.vaskivskyi.com/devices/ZenWiFiAXMini(XD4)/>) ([find it](https://amzn.to/3hYGuGl)), [ZenWiFi Pro XT12](https://asusrouter.vaskivskyi.com/devices/ZenWiFiProXT12/) ([find it](https://amzn.to/3im6UC5)), [ZenWiFi XD4 Plus](https://asusrouter.vaskivskyi.com/devices/ZenWiFiXD4Plus/) ([find it](https://amzn.to/3XtYOWp)), [ZenWiFi XD5](https://asusrouter.vaskivskyi.com/devices/ZenWiFiXD5/) ([find it](https://amzn.to/3YrhgjM)), [ZenWiFi XD6](https://asusrouter.vaskivskyi.com/devices/ZenWiFiXD6/) ([find it](https://amzn.to/3jW23s4)), [ZenWiFi XD6S](https://asusrouter.vaskivskyi.com/devices/ZenWiFiXD6S/) ([find it](https://amzn.to/3YMbyIZ)), [ZenWiFi XT9](https://asusrouter.vaskivskyi.com/devices/ZenWiFiXT9/) ([find it](https://amzn.to/3JZOgLF))

**💛 Expected to work:** [RT-AX3000P](https://asusrouter.vaskivskyi.com/devices/RT-AX3000P/) ([find it](https://amzn.to/3RPa2UO)), [RT-AX52](https://asusrouter.vaskivskyi.com/devices/RT-AX52/) ([find it](https://amzn.to/40Ph3sO)), [RT-AX5400](https://asusrouter.vaskivskyi.com/devices/RT-AX5400/) ([find it](https://amzn.to/4aCdvyu)), [RT-AX57](https://asusrouter.vaskivskyi.com/devices/RT-AX57/) ([find it](https://amzn.to/3IWnZNx)), [RT-AX57 Go](https://asusrouter.vaskivskyi.com/devices/RT-AX57Go/) ([find it](https://amzn.to/47kE9db)), [RT-AX57M](https://asusrouter.vaskivskyi.com/devices/RT-AX57M/) ([find it](https://amzn.to/3vbVl6k)), [RT-AX59U](https://asusrouter.vaskivskyi.com/devices/RT-AX59U/) ([find it](https://amzn.to/3CVCVYO)), [TUF-AX4200](https://asusrouter.vaskivskyi.com/devices/TUF-AX4200/) ([find it](https://amzn.to/3kexPjC)), [ZenWiFi XD4S](https://asusrouter.vaskivskyi.com/devices/ZenWiFiXD4S/) ([find it](https://amzn.to/3E341xI))

</details>

<details>
<summary><b>WiFi 5 | 802.11ac</b> — 20 devices</summary>

**💚 Confirmed:** [4G-AC55U](https://asusrouter.vaskivskyi.com/devices/4G-AC55U/) ([find it](https://amzn.to/3jIWQDu)), [BRT-AC828](https://asusrouter.vaskivskyi.com/devices/BRT-AC828/) ([find it](https://amzn.to/3X2wSL5)), [DSL-AC68U](https://asusrouter.vaskivskyi.com/devices/DSL-AC68U/) ([find it](https://amzn.to/3Z5k32H)), [Lyra Mini](https://asusrouter.vaskivskyi.com/devices/LyraMini/) ([find it](https://link.amazon/B06rhWxwo)), [RT-AC1200](https://asusrouter.vaskivskyi.com/devices/RT-AC1200/) ([find it](https://link.amazon/B0diIA2a1)), [RT-AC1200G+](https://asusrouter.vaskivskyi.com/devices/RT-AC1200G+/) ([find it](https://link.amazon/B0aXKrwgL)), [RT-AC51U](https://asusrouter.vaskivskyi.com/devices/RT-AC51U/) ([find it](https://amzn.to/3WMy2sq)), [RT-AC52U B1](https://asusrouter.vaskivskyi.com/devices/RT-AC52UB1/) ([find it](https://amzn.to/3QcrCkk)), [RT-AC5300](https://asusrouter.vaskivskyi.com/devices/RT-AC5300/) ([find it](https://amzn.to/3ZcJQpY)), [RT-AC57U V3](https://asusrouter.vaskivskyi.com/devices/RT-AC57UV3/) ([find it](https://amzn.to/3VAxDbx)), [RT-AC58U](https://asusrouter.vaskivskyi.com/devices/RT-AC58U/) ([find it](https://amzn.to/3G98Mpl)), [RT-AC66U](https://asusrouter.vaskivskyi.com/devices/RT-AC66U/) ([find it](https://amzn.to/3WTtTD8)), [RT-AC66U B1](https://asusrouter.vaskivskyi.com/devices/RT-AC66UB1/) ([find it](https://amzn.to/3vtZ4Jm)), [RT-AC68U](https://asusrouter.vaskivskyi.com/devices/RT-AC68U/) ([find it](https://amzn.to/3i6dQTE)), [RT-AC85P](https://asusrouter.vaskivskyi.com/devices/RT-AC85P/) ([find it](https://amzn.to/3kMiDdU)), [RT-AC86U](https://asusrouter.vaskivskyi.com/devices/RT-AC86U/) ([find it](https://amzn.to/3CbRarK)), [RT-AC87U](https://asusrouter.vaskivskyi.com/devices/RT-AC87U/) ([find it](https://amzn.to/3i4sUkE)), [RT-AC88U](https://asusrouter.vaskivskyi.com/devices/RT-AC88U/) ([find it](https://amzn.to/3FYRYBy)), [RT-ACRH17](https://asusrouter.vaskivskyi.com/devices/RT-ACRH17/) ([find it](https://amzn.to/3i6dWL0)), [ZenWiFi AC Mini (CD6)](<https://asusrouter.vaskivskyi.com/devices/ZenWiFiACMini(CD6)/>) ([find it](https://amzn.to/3RU7vrL))

</details>

<details>
<summary><b>WiFi 4 | 802.11n</b> — 1 devices</summary>

**💚 Confirmed:** [RT-N66U](https://asusrouter.vaskivskyi.com/devices/RT-N66U/) ([find it](https://amzn.to/3i7eP5Z))

</details>

## Support the library

### Issues and pull requests

If you have found an issue or want to ask for a new feature, open an [issue](https://github.com/Vaskivskyi/asusrouter/issues/new/choose). [Pull requests](https://github.com/Vaskivskyi/asusrouter/pulls) are welcome as well

### Other support

This library is a free-time project. If you like it, you can [buy me a coffee](https://www.buymeacoffee.com/vaskivskyi)

You can also support the library by using the Amazon links in the device list. Any purchase, even one not related to the product, might bring a small commission to the project

[^amazon]: As an Amazon Associate I earn from qualifying purchases. Not like I ever got anything yet (:
