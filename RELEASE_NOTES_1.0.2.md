# Marstek BLE 1.0.2

## Deutsch

Stabilitätsupdate für die CT002-BLE-Verbindung.

### Geändert

- Ein zwischengespeicherter CT002-BLE-Client wird nach Fehlern bei Request, GATT-Schreibvorgang, Antwort oder Parsing verworfen.
- Der nächste Coordinator-Poll baut dadurch eine frische BLE-Verbindung auf, statt einen von BlueZ bereits verworfenen Client weiterzuverwenden.
- Das Trennen einer veralteten BLE-Verbindung ist auf 5 Sekunden begrenzt, damit ein hängender BlueZ-Disconnect die Wiederherstellung nicht blockiert.
- Eine noch wartende Response-Future wird vor dem Verbindungsabbau sauber abgebrochen und entfernt.

### Behoben

- Wiederherstellung nach dem BlueZ-Fehler `org.bluez.Error.Failed Not connected`, obwohl der Client intern noch als verbunden gemeldet wurde.
- Verhindert, dass CT002-Daten durch einen veralteten persistenten BLE-Client über längere Zeit nicht mehr aktualisiert werden.

### Verifikation

- Regressionstest für fehlgeschlagene GATT-Schreibvorgänge ergänzt.
- Regressionstest für hängende Disconnects ergänzt.
- Keine Änderungen an Config Flow, Entity-IDs, Migrationen oder dem Venus-BLE-Verhalten.
- Keine zusätzlichen BLE-Requests.

---

## English

Stability update for the CT002 BLE connection.

### Changed

- A cached CT002 BLE client is discarded after request, GATT write, response, or parsing failures.
- The next coordinator poll therefore establishes a fresh BLE connection instead of reusing a client that BlueZ has already invalidated.
- Disconnecting a stale BLE client is limited to 5 seconds so a hanging BlueZ disconnect cannot block recovery.
- Any pending response future is cancelled and cleared before the connection is dropped.

### Fixed

- Recovery after the BlueZ error `org.bluez.Error.Failed Not connected` while the client still reported itself as connected.
- Prevents CT002 data from remaining unavailable for an extended period because a stale persistent BLE client kept being reused.

### Verification

- Added regression coverage for failed GATT writes.
- Added regression coverage for hanging disconnects.
- No changes to Config Flow, entity IDs, migrations, or Venus BLE behavior.
- No additional BLE requests.
