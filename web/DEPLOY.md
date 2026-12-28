# Deploy Micro Radar Web on NearlyFreeSpeech.NET

This folder is a self-contained static site. Upload it into a **subfolder of an
existing NFSN site**. No DNS changes are required.

Example public URL after upload:

`https://www.example.com/radar/`

## What to upload

Upload the contents of `web/` (not the parent repository) into a new folder
such as `radar` under the site's public web root:

- `index.html`
- `manifest.webmanifest`
- `sw.js`
- `proxy.php`
- `.htaccess`
- `css/`
- `js/`
- `icons/`

You can skip `tests/` and this `DEPLOY.md` file. Do not upload OpenSky
credentials or API keys; users enter those in the app, and they stay in the
browser on that device.

A zip of the deployable files may also be provided as `micro-radar-web.zip`.

## Upload steps (SFTP)

1. In the NFSN member control panel, note the site's SFTP hostname and the
   public folder for the existing site (often `/home/public` or similar).
2. Connect with any SFTP client using the site credentials.
3. Create a subfolder, for example `radar`, inside that public folder.
4. Upload the files listed above into the subfolder, keeping `css/`, `js/`,
   and `icons/` as directories.
5. Open `https://your-existing-domain/radar/` over **HTTPS**.

Relative paths, the web app manifest, and the service worker are written so
the app works from a subfolder. PHP must be enabled for `proxy.php`. NFSN
shared hosting already supports PHP.

## Why `proxy.php` is included

Browsers block some ADS-B APIs (notably `adsb.lol` and OpenSky) because those
servers do not allow cross-origin JavaScript. `proxy.php` forwards only a
fixed set of operations to:

- `api.adsb.lol`
- `api.airplanes.live`
- `opensky-network.org`
- `auth.opensky-network.org`
- `api.adsbdb.com`

It rejects every other host and path. The app uses the proxy automatically
when a direct browser request fails.

## iPhone / iPad

1. Open the HTTPS URL in Safari.
2. Tap Share, then **Add to Home Screen**.
3. Launch Micro Radar from the Home Screen icon for a standalone window.

Location access is optional. If you allow it, Settings can fill latitude and
longitude from the device GPS.
