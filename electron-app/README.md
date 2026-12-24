# B-Chat1493 Desktop (Electron)

Native window around your deployed site, packaged by `electron-builder`:
Windows `.exe` (NSIS wizard) + `.msix`, macOS `.dmg`, Linux `.deb`.

## Installer behaviour
- **Windows wizard**: choose install folder; desktop + Start Menu shortcuts are created (`oneClick: false`).
- **First launch** (all platforms): asks where received files should be saved, and whether to launch at sign-in. Saved in the app's user-data folder; delete `bchat-config.json` there to re-run it.
- Not built: a "route messages through this computer instead of the server" mode. Chats go through the site's encrypted server. That would be a separate project (a local relay), so it is intentionally not offered rather than shipped half-working.

## Build locally
```bash
cd electron-app && npm install
BCHAT_URL=https://your-site.onrender.com npm run build:win    # .exe + .msix (on Windows)
npm run build:mac     # .dmg — must be run on a Mac
npm run build:linux   # .deb
```
CI does all of this on push to `main` (`.github/workflows/desktop-release.yaml`). Builds are unsigned, so Windows/macOS show an "unknown publisher" warning on first run.
