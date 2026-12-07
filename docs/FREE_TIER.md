# Getting a free tracking API key

ParcelHub doesn't ship with a shared key. Each person uses their own free account, so quotas aren't shared and nobody else sees your packages. You have two ways to do it:

- **Yourself**: follow the steps below (about 5 minutes).
- **With Claude Code**: open this repo in Claude Code and say *"set up a free tracking provider for ParcelHub"*. It follows [CLAUDE.md](../CLAUDE.md), walks you through sign-up in the browser, and has you paste the key into ParcelHub yourself, so the key never passes through the chat.

## 17TRACK (recommended)

1. Go to <https://api.17track.net> and create a free account (no credit card).
2. In the dashboard, open **Settings → Security** and copy the **Access Key**.
3. In ParcelHub: **Settings → Tracking data → 17TRACK API key** → paste → **Save**.

How the quota works: the free account comes with a **one-time trial quota** (about 100 tracking numbers), not a monthly one. After that it's paid. Registering a new number uses one unit; after that, 17TRACK follows the parcel by itself and ParcelHub's checks are free. Deleting and re-adding the same number uses quota again, so prefer **Archive**. ParcelHub warns you when 10 or fewer are left.

Settings shows how much quota is left.

## Ship24

1. Go to <https://www.ship24.com/tracking-api>, create an account and subscribe to the **free** plan.
2. Copy the default API key from the dashboard.
3. In ParcelHub: **Settings → Ship24 API key** → paste → **Save**.

The free plan renews every month (about 10 shipments). Add it as a backup: ParcelHub switches to it automatically when 17TRACK fails or runs out.

## Which one is used?

With provider **Automatic**, ParcelHub uses 17TRACK if that key is set, otherwise Ship24, otherwise Demo. You can force one in Settings.
