# Marstek BLE 1.0.4

## Deutsch

Venus-Sensoren zeigen für jeden Speicher separat, wann die letzte gültige BMS-Abfrage gelang (`last_successful_sample`), ob die letzte Abfrage erfolgreich war (`last_poll_success`) und ob der Wert aus dem Cache stammt (`sample_is_cached`). Auch bei gleichem Ladezustand wird der Zeitstempel nach einer gültigen Abfrage aktualisiert.

Automationen, die frische Daten brauchen, sollten Erfolg und Alter je Speicher prüfen. Bestehende Entity-IDs und Abfrageintervalle bleiben gleich. Die Änderung stellt eine unterbrochene Bluetooth-Verbindung nicht wieder her.

## English

Venus sensors now expose the last valid BMS sample time (`last_successful_sample`), latest poll outcome (`last_poll_success`) and cache status (`sample_is_cached`) per battery. A valid poll advances the timestamp even when the state of charge stays the same.

Automations that require fresh data should check poll success and sample age for each battery. Entity IDs and polling intervals are unchanged. This change does not restore lost Bluetooth connectivity.
