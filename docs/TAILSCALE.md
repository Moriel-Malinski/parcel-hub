# Reaching ParcelHub from anywhere with Tailscale

ParcelHub runs on your computer at home. At home, your phone reaches it over Wi-Fi. Away from home (work, a hotel in Germany, mobile data), use **Tailscale**: a free private network between your own devices. Nothing is opened to the public internet.

## 1. Install Tailscale

1. On the computer that runs ParcelHub: install from <https://tailscale.com/download> and sign in.
2. On your phone: install the Tailscale app (Android / iPhone) and sign in **with the same account**.
3. Turn Tailscale on in the phone app.

## 2. Open ParcelHub

When ParcelHub starts, the window lists an address marked `(Tailscale)`, starting with `100.`:

```
  Phone on Wi-Fi: http://100.101.102.103:8787  (Tailscale)
```

Open that address on your phone. With MagicDNS (on by default) you can use the computer's name instead:

```
http://my-computer:8787
```

Add it to your home screen, and it works the same at home and abroad.

## 3. Optional: HTTPS with your own name

Browsers give full PWA features (and later, push notifications) only over HTTPS. Tailscale can provide a real certificate, still visible **only inside your tailnet**:

```bash
tailscale serve --bg 8787
```

Then open `https://my-computer.<your-tailnet>.ts.net`. Turn it off with `tailscale serve --https=443 off`.

> ⚠️ Do **not** use `tailscale funnel`. Funnel publishes the app to the whole internet.

## 4. Tips

- The computer must be on and ParcelHub running. See the Windows tip below for starting it automatically.
- If the app says **Can't reach ParcelHub**, Tailscale is most likely off on the phone. Open the Tailscale app and turn it on. ParcelHub keeps trying, and opens by itself a few seconds later. The screen also shows the address it is trying, in case the icon on your home screen still points to an older address.
- To keep Tailscale on after the phone restarts: on Android, search the phone's Settings for "VPN", open Tailscale's entry there and turn on **Always-on VPN**. Leave "Block connections without VPN" off, or the phone loses the internet whenever Tailscale is not connected. On an iPhone, the Tailscale app has a similar setting, VPN On Demand.
- If the phone can't connect at home over Wi-Fi, check the Windows firewall allowed Python on **Private** networks.
- To share with family, invite them to your tailnet, or share just this one machine from the Tailscale admin console.

### Start with Windows

Press `Win + R`, type `shell:startup`, and put a shortcut to `start.bat` in that folder. ParcelHub then starts when you log in.
