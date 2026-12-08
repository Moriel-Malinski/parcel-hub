# Run ParcelHub on an always-on server

Your computer isn't always on, but a small Linux server (a VPS) is. ParcelHub runs there as a background service and is reachable only inside your private Tailscale network.

## 1. Install on the server

Requirements: Ubuntu or Debian, root access, and [Tailscale](https://tailscale.com/download/linux) installed and signed in to the same account as your phone.

```bash
ssh root@your-server
curl -fsSL https://raw.githubusercontent.com/Moriel-Malinski/parcel-hub/main/install-server.sh | bash
```

The script:

- installs Docker if it's missing, and puts ParcelHub in `/opt/parcelhub` (your data in `/opt/parcelhub/data`),
- runs it in a Docker container that starts on boot and restarts if it stops,
- opens the port on `127.0.0.1` only, so nothing is opened to the internet (Docker would otherwise bypass the firewall),
- publishes it in your tailnet over HTTPS with `tailscale serve`, and prints the address, e.g. `https://my-server.tailXXXX.ts.net`. It uses port 8443 if another app already uses 443.

Run it again any time: it updates and keeps your data.

## 2. Move your existing data (optional)

To keep your password, keys, Gmail connection and packages from the computer:

1. Stop ParcelHub on the computer (close its window).
2. On the server, stop ParcelHub too and put its empty data folder aside. Files copied into a folder that a running ParcelHub is writing to can damage the database:
   ```bash
   cd /opt/parcelhub && docker compose stop && mv data data.fresh
   ```
3. From the computer (PowerShell), copy the whole folder:
   ```powershell
   scp -r $HOME\parcel-hub\data root@your-server:/opt/parcelhub/
   ```
4. On the server:
   ```bash
   cd /opt/parcelhub && rm -f data/setup-code.txt && docker compose start
   ```
5. Open the app. When it shows your packages, delete the folder you put aside: `rm -r /opt/parcelhub/data.fresh`

Private carriers: copy `custom_carriers\*` to `/opt/parcelhub/custom_carriers/` the same way.

## 3. Use it

- Open the `https://…ts.net` address on your phone (Tailscale on) and install it as an app.
- Updates: **Settings → Update now** in the app, or run the install script again.
- Logs: `cd /opt/parcelhub && docker compose logs -f`
- Updates from the app work in Docker too, because the code folder is mounted into the container.
- Before every update ParcelHub copies `data/` to `/opt/parcelhub/backups/`. The copies hold your keys, like `data/` itself: keep that folder private, and delete old copies when you no longer need them.
- AI assistants: set `PARCELHUB_URL` to the server's `https://…ts.net` address.

## Turning off the copy on your computer

Once the server works: stop ParcelHub on the computer, and run `tailscale serve --https=443 off` there if you set it up earlier.
