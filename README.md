# Video-für-WhatsApp

Link eines Videos einfügen, das dir gefällt, und die Datei speichern oder auf dem Handy teilen. Unterstützt werden öffentliche Beiträge, unter anderem von Instagram, TikTok, YouTube, Facebook und X.

Wählbare Formate:

- **WhatsApp:** MP4 mit H.264 und AAC, standardmässig unter 16 MB
- **WhatsApp hohe Qualität:** dasselbe Format, grösseres Limit
- **MP4 hohe Qualität**
- **Original** ohne neue Umwandlung
- **Nur Ton** als M4A

Die App lädt nur den eingefügten Beitrag. Lade nur Videos, die du speichern und teilen darfst.

Die App hat eine eigene Benutzerverwaltung mit Passwort und Pocket ID / OIDC. Ohne Anmeldung sind weder Oberfläche noch Downloads erreichbar.

## Unraid

Image: `ghcr.io/paulg67/dl-fuer-whatsapp:latest`

### 1. Vorlage installieren

Im Unraid-Terminal:

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/PaulG67/dl-fuer-whatsapp/main/unraid/install-template.sh)
```

### 2. Container anlegen

1. **Docker → Container hinzufügen**
2. Vorlage **dl-fuer-whatsapp**
3. **Downloads** auf einen Ordner mit Schreibzugriff setzen
4. **Apply**

Web-UI: `http://UNRAID-IP:8797`

Beim ersten Öffnen legst du einen Administrator an. Danach ist die Anmeldung nötig.

### 3. Update erzwingen

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/PaulG67/dl-fuer-whatsapp/main/unraid/install-template.sh)
```

Dann **Docker → dl-fuer-whatsapp → Force Update**.

Wenn die Vorlage neue Felder hat: zusätzlich **Edit → Apply**.

Falls Unraid das Image nicht zieht: [Package dl-fuer-whatsapp](https://github.com/PaulG67/dl-fuer-whatsapp/pkgs/container/dl-fuer-whatsapp) → **Package settings → Change visibility → Public**.

## Anmeldung und Pocket ID

Die App hat eine eigene Benutzerverwaltung.

- Beim ersten Start einen Administrator mit Benutzername und Passwort anlegen
- Unter **Benutzer** weitere Konten anlegen
- Pro Benutzer wählen, ob die Anmeldung mit Benutzername und Passwort erlaubt ist
- Wenn das Passwort aus ist, geht nur noch Pocket ID
- Als Administrator unter **Benutzer** ein vergessenes Passwort neu setzen
- Jeder Benutzer ändert das eigene Passwort unter **Profil**

Für Pocket ID in den Einstellungen:

1. In Pocket ID eine vertrauliche Anwendung anlegen
2. Callback genau so: `https://deine-adresse/oidc/callback` oder `http://UNRAID-IP:8797/oidc/callback`
3. Issuer, Client-ID und Client-Secret eintragen, zum Beispiel `https://id.example.com`
4. Öffentliche Adresse setzen, falls die App hinter HTTPS hängt
5. **Pocket ID verwenden** einschalten

Ein Pocket-ID-Konto kommt nur herein, wenn in der App ein Benutzer mit gleichem Benutzernamen oder gleicher E-Mail existiert. Beim ersten erfolgreichen OIDC-Login wird die Verbindung gespeichert.

Im LAN darf der Issuer eine private HTTP-Adresse sein. Sonst HTTPS.

## Nutzung

1. In Instagram oder einer anderen App **Link kopieren** oder **Teilen**
2. In der Web-UI einfügen, oder die App bzw. den iPhone-Kurzbefehl im Teilen-Menü wählen
3. Format wählen und **Herunterladen**
4. **Datei speichern** oder **Teilen**

Auf Android die Seite in Chrome öffnen und zum Startbildschirm hinzufügen. Danach erscheint **Video** im Teilen-Menü, und der Link steht direkt im Feld.

Auf dem iPhone lässt Apple Webseiten nicht ins Teilen-Menü. Unter **Einstellungen → iPhone-Kurzbefehl** den signierten Kurzbefehl laden. Danach in Instagram **Teilen → Video-für-WhatsApp**. Die App öffnet sich mit dem Link im Feld.

Auf dem iPhone und anderen Handys kann der Browser die Datei an WhatsApp übergeben, wenn die Seite über HTTPS läuft. Im normalen Heimnetz speichert **Teilen** die Datei; danach in WhatsApp als Anhang senden.

Auf dem iPhone: Seite in Safari öffnen, **Teilen → Zum Home-Bildschirm**. Die App startet dann ohne Browserleiste und nutzt die untere Navigation.

Manche Beiträge brauchen deine eigene Anmeldung. Dann in den Einstellungen eine `cookies.txt` aus dem Browser ablegen.

## Variablen

| Variable | Default | Bedeutung |
| --- | --- | --- |
| `PORT` | `8797` | Web-UI |
| `DOWNLOAD_DIR` | `/downloads` | Fertige Videos |
| `CONFIG_DIR` | `/config` | Einstellungen, Verlauf, Cookies |
| `PUID` / `PGID` | `99` / `100` | Besitzer für Appdata und Downloads |
| `TZ` | `Europe/Zurich` | Zeitzone |

## Lokal

```bash
docker compose up -d --build
```

Die Dateien liegen danach in `./downloads`.
