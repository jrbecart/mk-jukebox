# Switching the arcade on from a phone

The cabinet (Dell OptiPlex 9010) is on the network through a **USB Wi-Fi dongle**
(`wlan0`, Realtek 8822BU). Its built-in **Ethernet** port (`eth0`, Intel,
MAC `<cabinet-mac>`) is not plugged in. That decides what's possible:

| Way | What you need | Phone does |
|-----|---------------|-----------|
| **A. Smart plug** (simplest, works with Wi-Fi) | a Wi-Fi smart plug + one BIOS setting | tap the plug's app |
| **B. Wake-on-LAN** | an **Ethernet cable** to the router (or a Wi-Fi-to-Ethernet adapter) | tap a WoL app |

Wake-on-LAN can't work over the current Wi-Fi: the USB dongle loses power when
the PC is off and has no wake support. The Ethernet card can (checked:
`Supports Wake-on: pumbg`, `Wake-on: g`).

Either way, **switch off with the jukebox page**: *System → Shut down*. Batocera
saves its settings on a clean shutdown; never cut the power while it runs.

## A. Smart plug + "power on when power comes back"

1. **BIOS, once** (needs a USB keyboard): start the cabinet, press **F2** at the
   Dell logo, *Power Management → AC Recovery* → **Power On**. *Apply*, *Exit*.
2. Plug the cabinet's power strip into a **Wi-Fi smart plug** (Tapo, Meross,
   Shelly, TP-Link Kasa…).
3. **To play:** turn the plug on in its app (or with Google/Alexa/Siri). The PC
   starts by itself; the arcade is ready in about a minute.
4. **To stop:** jukebox page → *System → Shut down*, wait ~20 s for the screen to
   go black, then turn the plug off.

Bonus: works from anywhere (the plug's app goes through the internet), and the
plug cuts standby power when the arcade is off.

## B. Wake-on-LAN (needs Ethernet)

1. Connect `eth0` to the router with a cable. No cable run possible? A
   powerline kit or a Wi-Fi extender with an Ethernet port, plugged into `eth0`,
   usually passes the wake packet too.
2. **BIOS, once** (F2 at the Dell logo), *Power Management*:
   **Deep Sleep Control → Disabled** (deep sleep cuts the network card's power),
   **Wake on LAN → LAN Only**.
3. Batocera already leaves Wake-on-LAN on. To set it at every boot, add
   `ethtool -s eth0 wol g` to `/userdata/system/custom.sh`. Check:
   ```sh
   ssh root@<cabinet-ip> 'ethtool eth0 | grep Wake-on'   # Wake-on: g
   ```
4. **Phone app:** *Wake On Lan* (Android) or *Mocha WOL* / *Wolow* (iPhone).
   MAC `<cabinet-mac>`, broadcast `<your network broadcast address, e.g. 192.168.1.255>`, port 9. Most apps offer a
   home-screen widget.
5. With a cable, the cabinet's IP may change (the router hands out a new one to
   the Ethernet card). Reserve an address for it in the router so the jukebox
   link and the cheat-sheet QR code stay right, or switch Wi-Fi off.

WoL works only on the home network. Many routers' apps (Freebox, Livebox,
FRITZ!Box, ASUS…) have a "Wake on LAN" button that also works from outside.
