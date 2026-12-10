# Marstek BLE 1.0.3

## Deutsch

Bei CT002-BLE-Timeouts kann jetzt temporär ein detailliertes Rohdatenlogging
aktiviert werden. Es erfasst FF01-Schreibvorgänge, alle empfangenen
FF02-Notifications und die Anzahl der Notifications bei Antwort-Timeouts.
So lassen sich auch bisher unbekannte Firmware-Antworten untersuchen.

Die Diagnose ist standardmäßig nicht aktiv. Aktivierung und Deaktivierung
sind in der README beschrieben. Das BLE-Protokoll, die Abfrageintervalle
und die drei Sekunden Antwortfrist bleiben unverändert.

Für [Firmware 104](https://github.com/Cappa83/marstek-ble-ha/issues/2)
erleichtert dieses Update die Fehlersuche; es ist noch keine
firmwarespezifische Protokollkorrektur.

## English

CT002 BLE timeout troubleshooting now supports temporary, detailed raw logging.
It captures FF01 writes, all received FF02 notifications and the number
of notifications observed on a response timeout, including unexpected frames.

Diagnostics are disabled by default; see the README for instructions.
The BLE protocol, polling intervals and three-second response timeout
are unchanged.

This update helps investigate [firmware 104](https://github.com/Cappa83/marstek-ble-ha/issues/2)
and does not yet include a firmware-specific protocol fix.
