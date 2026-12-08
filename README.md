# BTicino GO Integration for Home Assistant

[![GitHub Release](https://img.shields.io/github/v/release/abeilprincipino/BTicino-GO-Integration)](https://github.com/abeilprincipino/BTicino-GO-Integration/releases/latest)
[![Release](https://github.com/abeilprincipino/BTicino-GO-Integration/actions/workflows/release.yml/badge.svg)](https://github.com/abeilprincipino/BTicino-GO-Integration/actions/workflows/release.yml)
[![License](https://img.shields.io/github/license/abeilprincipino/BTicino-GO-Integration)](LICENSE)
[![IoT Class](https://img.shields.io/badge/IoT-local_push-blue)](custom_components/bticino_companion/manifest.json)

Home Assistant custom integration and Lovelace intercom card for
[BTicino GO Companion](https://github.com/abeilprincipino/BTicino-GO-Companion).

The integration talks to the companion service running on the intercom, keeps a persistent local
connection to its `/api/v3` API, and turns it into native Home Assistant entities. It also ships the
**BTicino Go Intercom** card, which shows the intercom camera, rings on incoming calls, and lets you
answer, talk, hang up, and unlock from a dashboard.

## Table of Contents

- [Requirements](#requirements)
- [Installation](#installation)
- [Setup](#setup)
- [Intercom Card](#intercom-card)
- [Doorbell notifications with the picture](#doorbell-notifications-with-the-picture)
- [Answer or decline from a notification](#answer-or-decline-from-a-notification)
- [Ring clips](#ring-clips)
- [Entities](#entities)
- [Updating](#updating)
- [Remote access to the video](#remote-access-to-the-video)
- [Troubleshooting](#troubleshooting)
- [Development](#development)

## Requirements

- Home Assistant `2025.2.0` or later.
- [HACS](https://hacs.xyz/), or manual installation of a custom component.
- A rooted BTicino Classe 300X or Classe 100X running BTicino GO Companion. Home Assistant can
  install it over SSH (see [Setup](#setup)), or install it by hand: see
  [BTicino GO Companion — Installation](https://github.com/abeilprincipino/BTicino-GO-Companion#installation).
- The companion reachable from Home Assistant, usually at `http://<intercom-ip>:8080`.
- The companion WebUI setup completed (admin account created at `http://<intercom-ip>/`).
- For camera, two-way audio and answering calls, the intercom must have valid Flexisip users and
  routing, usually provisioned by pairing the official BTicino Door Entry mobile app once, and the
  companion SIP user provisioned by its installer.

## Installation

### HACS

Prerequisite: [HACS](https://hacs.xyz/) must already be installed in Home Assistant.

Add this repository to HACS as a custom repository:

[![Add Repository](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=abeilprincipino&repository=BTicino-GO-Integration&category=integration)

Or manually, in `HACS > ⋮ > Custom repositories`:

- Repository: `https://github.com/abeilprincipino/BTicino-GO-Integration`
- Type: `Integration`

Then search for `BTicino Companion` in HACS, download it, and restart Home Assistant.

### Manual

1. Download `bticino_companion.zip` from the
   [latest release](https://github.com/abeilprincipino/BTicino-GO-Integration/releases/latest), or
   clone this repository.
2. Copy the integration directory into your Home Assistant configuration directory:

   ```text
   <config>/custom_components/bticino_companion
   ```

3. Restart Home Assistant.

The intercom card is part of the integration: there is no separate card to install.

## Setup

[![Add Integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=bticino_companion)

### Installing the Companion from Home Assistant

On a rooted intercom reachable over SSH you do not need a terminal:

1. **Settings → Devices & services → Add integration → BTicino Companion → Install the Companion on the intercom.**
2. Enter the intercom's IP address and its SSH username (`root`) and password. The password is used
   only during this setup and is never stored.
3. Home Assistant installs the latest Companion release and shows its progress. If the installer
   fails, its `FAIL:` lines are shown and you can run it again.
4. On a new Companion, choose the username and password of its web interface (8 to 72 bytes).
5. Reboot the intercom when asked: incoming calls reach the Companion only after a reboot.

To reinstall later — for example to repair an installation — open the integration entry and choose
**Reconfigure**. The SSH key of the intercom is checked against the one seen at installation; tick
*The intercom was reflashed: accept its new SSH key* only if you really reflashed it.

### Connecting to an installed Companion

1. Go to `Settings > Devices & services`.
2. The companion is discovered automatically over mDNS (`_bticomp._tcp.local.`). Click
   `Configure` on the discovered device. If it is not discovered, click `Add integration`, choose
   `BTicino Companion`, then `Connect to an installed Companion`, and enter the companion URL, for
   example `http://192.168.1.50:8080`.
3. Enter the code the flow asks for:
   - **Claim code** (`xxxx-xxxx`) — for a companion that has never been paired. It is shown on the
     Home Assistant page of the companion WebUI.
   - **Recovery code** (`xxxx-xxxx`) — for a companion that is already claimed, for example after
     reinstalling Home Assistant or removing the integration. Issue a temporary recovery code from
     the companion WebUI and enter it.
4. Submit. The device and its entities are created.

If the flow aborts with *"Finish the Companion WebUI setup before connecting Home Assistant"*, open
`http://<intercom-ip>/` and create the admin account first.

If the stored credentials stop working, Home Assistant starts a reauthentication flow that asks for
a new code in the same way.

## Intercom Card

When the integration is set up it registers the card as a Lovelace resource automatically
(`/bticino_companion_static/bticino-go-intercom-card.js`). No manual resource entry is needed.

Add it to a dashboard from `Edit dashboard > Add card > BTicino Go Intercom`, or in YAML:

```yaml
type: custom:bticino-go-intercom-card
camera: camera.main_gate
name: Front Door
```

| Option | Required | Description |
| --- | --- | --- |
| `camera` | yes | The companion camera entity of the entrypoint to show. |
| `name` | no | Card title. Defaults to the camera's friendly name. |
| `clips` | no | Number of recent ring clips shown under the controls, 0–50 (default 10). 0 hides them. |
| `unlocks` | no | Per-lock overrides, keyed by entrypoint id: `icon`, `name` (button tooltip) and `hide`. |

The card shows one unlock button for the camera's own entrypoint and for every other entrypoint of
the intercom that can unlock but has no camera (lights, a gate), in the order the Companion lists
them. The lock of another entrypoint with a camera is left to that camera's card, so a card never
opens a door it does not show; `hide: false` adds it back, `hide: true` hides any lock. Each
defaults to `mdi:lock-open` and the entrypoint label:

```yaml
type: custom:bticino-go-intercom-card
camera: camera.ingresso
unlocks:
  main:
    icon: mdi:door-open
  luci:
    icon: mdi:lightbulb-on
    name: Luci scale
  cancello:
    icon: mdi:gate-open
```

What the card does:

- Shows the latest snapshot while idle.
- **Intercom unavailable**: while the intercom firmware restarts (for example the reload that
  follows a ringer unmute, about 25 s) or the Companion cannot reach it, the doors, cameras, ringer,
  voicemail and Ringing sensor are unavailable in Home Assistant, and the card shows "Intercom
  unavailable" without call or unlock buttons. Needs a Companion that reports
  `intercom_unavailable`; with an older one, nothing changes.
- **Live view** (green phone button): opens a WebRTC session through Home Assistant and shows the
  live video with audio.
- **Incoming call**: shows a ringing overlay and a muted ringing preview. The green button answers
  the call; the microphone is requested only when you answer. The red button declines it, which
  also stops the indoor unit ringing.
- **Hang up / end live view** (red button), **mute microphone** while in a call, and **unlock**
  any lock of the intercom (one button each).
- Shows *Answered elsewhere* when another client answers the call.

The microphone needs a secure context: open Home Assistant over HTTPS (or `localhost`) for two-way
audio. Over plain HTTP the card still shows video and can answer, but cannot send audio.

## Doorbell notifications with the picture

Every stream-capable entrypoint gets an image entity, **"<entrypoint> last doorbell ring"**. The
Companion takes its picture about 2–3 seconds after each SIP ring, and the entity's state is the
time of that picture: it changes only on a new ring, never on a live view. Trigger notifications on
it rather than on the Ringing sensor, which turns on before the picture exists.

Pick the entity from the entity list (its id is derived from the device and entrypoint names), then:

```yaml
automation:
  - alias: Doorbell notification
    triggers:
      - trigger: state
        entity_id: image.REPLACE_WITH_YOUR_ENTITY
        not_from:
          - unknown
          - unavailable
        not_to:
          - unknown
          - unavailable
    actions:
      - action: notify.mobile_app_REPLACE_WITH_YOUR_PHONE
        data:
          message: Someone is at the door
          data:
            image: /api/image_proxy/image.REPLACE_WITH_YOUR_ENTITY
```

If the Companion cannot open the stream during a ring, no picture is taken and the entity does not
change, so no notification is sent for that ring.

## Answer or decline from a notification

The card answers or declines the ringing call when its dashboard is opened with
`?bticino_answer=<camera>` or `?bticino_decline=<camera>`, where `<camera>` is the card's `camera`
entity. Point the actions of the doorbell notification at the view that holds the card:

```yaml
      - action: notify.mobile_app_REPLACE_WITH_YOUR_PHONE
        data:
          message: Someone is at the door
          data:
            image: /api/image_proxy/image.REPLACE_WITH_YOUR_ENTITY
            actions:
              - action: URI
                title: Answer
                uri: /lovelace/intercom?bticino_answer=camera.REPLACE_WITH_YOUR_CAMERA
              - action: URI
                title: Decline
                uri: /lovelace/intercom?bticino_decline=camera.REPLACE_WITH_YOUR_CAMERA
```

Replace `/lovelace/intercom` with the path of your view. Both actions open the Home Assistant app:
the call is answered or declined once the card has loaded, exactly as with its buttons. A link
opened after the call stopped ringing (answered elsewhere, declined, timed out) does nothing. The
parameter is removed from the address once read, so reloading the page does not act again.

To decline without opening the app, call the action `bticino_companion.hangup_call` from a
notification action instead. It declines the ringing call (or ends the one in progress) and closes
it on the intercom bus, like the intercom's hang-up key, so the next ring is not answered with
*busy*. It does nothing when no call is up. With several Companions, set `config_entry_id`.

```yaml
automation:
  - alias: Decline the doorbell from a notification
    triggers:
      - trigger: event
        event_type: mobile_app_notification_action
        event_data:
          action: DECLINE_DOORBELL
    actions:
      - action: bticino_companion.hangup_call
```

The notification then carries `- action: DECLINE_DOORBELL` / `title: Decline` among its actions.

## Ring clips

On every doorbell ring the Companion records the first 15 seconds of video, also when nobody
answers and no card is open. The recording stops early when someone answers.

- **Video only.** The intercom sends no audio before the call is answered.
- **It needs the inbound SIP call**, like the ring picture: the Flexisip provisioning done by the
  installer. Without it no clip is recorded.
- **It starts 2–3 seconds after the ring**: the time to open the stream and receive the first full
  frame.
- **The intercom keeps only the last clip of each entrypoint.** Home Assistant downloads each new clip
  into **Media › My media › bticino_go**, with the ring picture as its thumbnail when it was taken
  within a minute of the clip. If Home Assistant is
  offline at the ring, the clip is downloaded when it reconnects, unless another ring replaced it.
- **Retention:** Settings › Devices & services › BTicino Companion › Configure › *Ring clip
  retention (days)*. Default 30; 0 keeps clips forever.
- The intercom card shows the latest clips under its controls; tap one to play it, and use the
  trash button in the player to delete it (with its thumbnail). A deleted clip is not downloaded
  again from the intercom, also after a restart. Set
  `clips: 0` to hide them, or another number up to 50:

  ```yaml
  type: custom:bticino-go-intercom-card
  camera: camera.main_door
  clips: 6
  ```

Each saved clip fires the event `bticino_companion_ring_clip_saved` with `entrypoint_id`,
`recorded_at`, `path`, `poster_path` and `media_content_id`. Example notification with the ring
picture and a link to the clips:

```yaml
automation:
  - alias: Doorbell clip saved
    triggers:
      - trigger: event
        event_type: bticino_companion_ring_clip_saved
    actions:
      - action: notify.mobile_app_my_phone
        data:
          title: Doorbell
          message: "New ring clip at {{ as_timestamp(trigger.event.data.recorded_at) | timestamp_custom('%H:%M') }}"
          data:
            image: /api/image_proxy/image.main_door_last_doorbell_ring
            url: /media-browser/browser
```

Replace `image.main_door_last_doorbell_ring` with your "Last doorbell ring" image entity, and `notify.mobile_app_my_phone` with your own notify service.

## Entities

Entities are created from what the companion reports and appear or disappear as its capabilities
change. They include:

- **Camera** — one per stream-capable entrypoint, with live WebRTC view and snapshot preview.
- **Image** — `last doorbell ring` per stream-capable entrypoint, the picture taken at the last ring.
- **Binary sensor** — `Ringing`.
- **Sensors** — call state and diagnostics.
- **Buttons** — unlock per entrypoint, system reboot and service restarts when exposed by the
  companion.
- **Switches** — ringer mute and voicemail, when supported by the model.
- **Update** — `Companion Firmware`, when companion update control is enabled and exposed. Installing
  from Home Assistant makes the companion download, verify and install the release itself.

## Updating

- **HACS** — HACS shows new releases of this repository; update and restart Home Assistant.
- **Manual** — replace `custom_components/bticino_companion` and restart Home Assistant.
- **Betas** — betas are published as GitHub pre-releases (for example `2026.11.1b1`). In HACS, open
  this repository, choose **⋮ > Redownload** and enable **Show beta versions** to install one.

After an update, reload the dashboard (or clear the browser cache) so the browser loads the new card.

The companion itself is updated separately, from its `Companion Firmware` update entity or by running
its installer again.

## Remote access to the video

Home Assistant remote access (Home Assistant Cloud, a reverse proxy, a Cloudflare Tunnel with a
public hostname) carries the dashboard and the call signaling, not the video. The video is a
WebRTC stream between your phone and the intercom: away from home, if the card rings or the
intercom clicks but the picture stays black, the stream has no path between the two.

Pick one of these paths:

| Path | What you need | Works when your home line is behind CGNAT | Verified with this integration |
| --- | --- | --- | --- |
| [VPN to your home network](#vpn-to-your-home-network) | A VPN app active on the phone | Tailscale: yes. WireGuard: only with a reachable endpoint | Not yet |
| [TURN server](#turn-server) | A TURN server you run or rent | Yes | Not yet |
| Home Assistant Cloud | A Home Assistant Cloud subscription | Yes | Not yet |

If a path works or fails for you, please say so in an issue, with your network setup.

Home Assistant Cloud carries the video through its TURN relay, not through its remote UI: Home
Assistant passes the relay to the companion with every call, so there is nothing to configure.

### VPN to your home network

With a VPN the phone is on your home network, so it reaches the intercom on UDP `8555` exactly as
at home.

- **Tailscale:** run Tailscale on a machine in your home network (for example the Home Assistant
  Tailscale add-on) as a subnet router for the intercom's subnet, approve the route in the
  Tailscale admin console, and keep Tailscale on in the phone. It also works when your home line
  has no public IP.
- **WireGuard:** the phone's tunnel must route the intercom's subnet (`AllowedIPs`), and the
  WireGuard server at home needs a reachable UDP port, so a public IP or a forward on your router.

### TURN server

A TURN server relays the stream when no direct path exists. Add it to Home Assistant's
`configuration.yaml`; the integration passes Home Assistant's ICE servers to the companion with
every call:

```yaml
web_rtc:
  ice_servers:
    - url: "turn:turn.example.com:3478"
      username: "user"
      credential: "secret"
```

- Run your own (for example coturn on a small VPS) or use a hosted TURN service.
- The relay carries the whole stream, so count its traffic against your server's or provider's
  allowance.
- The browser receives these credentials to open the stream, so any Home Assistant user who opens
  the card can read them. Use credentials dedicated to this purpose.

### Cloudflare Tunnel and other reverse proxies

A Cloudflare Tunnel with a public hostname (the `cloudflared` add-on or container) and reverse
proxies such as Nginx or Traefik carry HTTP and WebSocket only. They make Home Assistant reachable,
which the video still needs for signaling, but they do not carry the video itself: combine them
with one of the paths above.

### Is my home line behind CGNAT?

Compare the WAN (internet) IPv4 address shown in your router's status page with the IPv4 address
shown by a "what is my IP" website, from a device at home. Many of those sites show your IPv6
address first: compare the IPv4 one. If they are the same, your line has a public IP.
If they differ, your router is not directly on the internet:

- a WAN IP from `100.64.` to `100.127.` means CGNAT: your provider shares one public IP among
  several customers, and no forward can reach your home;
- a WAN IP starting with `10.`, `172.16.` to `172.31.` or `192.168.` usually means another router
  (often the provider's modem) sits in front of yours: a forward then has to be set on that one
  too, or that one may itself be behind CGNAT.

## Troubleshooting

### Companion is not discovered

- Confirm the companion is running: `http://<intercom-ip>:8080/api/v3/health` must respond.
- Confirm mDNS (UDP `5353`) is allowed between Home Assistant and the intercom.
- Add the integration manually with the companion URL.

### Pairing fails

- Use the claim code for a new companion and a recovery code for one that is already claimed.
- The recovery code is temporary: issue a new one from the companion WebUI if it is rejected.

### Camera or card does not stream

- Confirm TCP `8080` on the intercom is reachable from Home Assistant, and UDP `8555` (WebRTC ICE)
  from the browser when it is on your home network.
- Away from home, see [Remote access to the video](#remote-access-to-the-video): Home Assistant
  remote access alone does not carry the video.
- Confirm the official BTicino Door Entry app has been paired at least once: an empty
  `/etc/flexisip/users/users.db.txt` on the intercom means SIP/media provisioning is missing.

### The card rings but has no Answer button

The companion SIP user is missing from Flexisip, so incoming calls are not forked to the companion.
Run the companion installer again and restart Flexisip or reboot the intercom. This also happens
after logging out and back in from the BTicino Door Entry app. See
[Answering Calls from Home Assistant](https://github.com/abeilprincipino/BTicino-GO-Companion#answering-calls-from-home-assistant).

### The card does not appear or shows an old version

- Confirm the integration is set up: the card resource is registered when the first entry loads.
- Reload the page with the browser cache cleared.

### Download diagnostics

`Settings > Devices & services > BTicino Companion > ⋮ > Download diagnostics` produces a file to
attach to an [issue](https://github.com/abeilprincipino/BTicino-GO-Integration/issues).

## Development

The integration is a standard Home Assistant custom component under
`custom_components/bticino_companion`:

- `manifest.json` — domain, `local_push` class, zeroconf type.
- `config_flow.py` — user, zeroconf, claim, recovery and reauth steps.
- `api.py`, `websocket.py` — client for the companion `/api/v3` API and its websocket.
- `coordinator.py` — connection and state.
- `dynamic_entities.py` — creates and removes entities as the companion state changes.
- `websocket_api.py` — Home Assistant websocket commands used by the card (WebRTC offer, candidate,
  close, unlock, answer, hang up).
- `www/bticino-go-intercom-card.js` — the intercom card.

Tests run in Docker: `docker build .` (see the [Dockerfile](Dockerfile)).

Pull requests target the `develop` branch; betas are published from `develop` before changes reach
`main` and an official release. See [CONTRIBUTING.md](CONTRIBUTING.md).

This integration is developed together with
[BTicino GO Companion](https://github.com/abeilprincipino/BTicino-GO-Companion), since most features
consume companion API capabilities directly.

Originally started by [r0bb10](https://github.com/r0bb10).
