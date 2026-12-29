# Third-party notices

This release contains no third-party source code. The parent mod and the GCores service are required at runtime, but are not redistributed.

## Parent radio mod

- Name used in this repository: Custom Radio station mod
- Author: kunaiss
- Version used for compatibility testing: 2.0.3
- License: GNU General Public License, version 3 or later
- Project: [Custom Radio station mod](https://github.com/kunaiss/GTA-6-Custom-Radio-Station)
- Files included in this repository: none
- Files modified: none

This add-on uses the parent mod's internet-radio `streams.txt` format and its multiple-stations mode. The parent mod owns the station list, station entry, playback, and user interface. Install it separately. No parent-mod source code is copied or modified here.

## GCores FM

- Service: [GCores](https://www.gcores.com/)
- Role: Source of the public program metadata and audio referenced by the relay
- Files included in this repository: none

GCores FM, its programs, names, and artwork belong to GCores. The relay fetches public program metadata at runtime and serves only a playlist of segment addresses. It does not redistribute program audio, artwork, or a bundled metadata cache. This project is unofficial and is not affiliated with or endorsed by GCores.

## Python standard library

The relay and its tests use only the Python standard library. No third-party Python packages are bundled or required.
