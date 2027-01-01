# Video-für-WhatsApp

Link eines Videos einfügen, das dir gefällt, und die Datei speichern oder auf dem Handy teilen. Unterstützt werden öffentliche Beiträge, unter anderem von Instagram, TikTok, YouTube, Facebook und X.

Wählbare Formate:

- **WhatsApp:** MP4 mit H.264 und AAC, standardmässig unter 16 MB
- **WhatsApp hohe Qualität:** dasselbe Format, grösseres Limit
- **MP4 hohe Qualität**
- **Original** ohne neue Umwandlung
- **Nur Ton** als M4A

Die App lädt nur den eingefügten Beitrag. Lade nur Videos, die du speichern und teilen darfst.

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

Web-UI nur im LAN: `http://UNRAID-IP:8797`

### 3. Update erzwingen

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/PaulG67/dl-fuer-whatsapp/main/unraid/install-template.sh)
```

Dann **Docker → dl-fuer-whatsapp → Force Update**.

Wenn die Vorlage neue Felder hat: zusätzlich **Edit → Apply**.

Falls Unraid das Image nicht zieht: [Package dl-fuer-whatsapp](https://github.com/PaulG67/dl-fuer-whatsapp/pkgs/container/dl-fuer-whatsapp) → **Package settings → Change visibility → Public**.

## Nutzung

1. In Instagram oder einer anderen App **Link kopieren**
2. In der Web-UI einfügen
3. Format wählen und **Herunterladen**
4. **Datei speichern** oder **An WhatsApp teilen**

Auf dem Handy kann der Browser die Datei an WhatsApp übergeben, wenn die Seite über HTTPS läuft. Im normalen Heimnetz speichert **Teilen** die Datei; danach in WhatsApp als Anhang senden.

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
