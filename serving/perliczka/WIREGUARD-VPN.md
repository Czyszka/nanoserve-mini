# WireGuard + SSH over VPN — plan (pomysł, NIE wdrożone)

Data: 2026-11-10. Status: **pomysł**. Nic z poniższego nie zostało jeszcze
skonfigurowane; plik zbiera ustalenia, gotowe szkice konfiguracji i decyzje do
podjęcia.

> **Aktualne, częściowo wdrożone: p2p serwer ↔ 10.50.11.1** — stan, klucze,
  konfiguracja i blocker UFW: [WIREGUARD-P2P.md](WIREGUARD-P2P.md).

## Cel

Dostęp SSH z serwera perliczka (`10.50.13.1`) do komputera klienta (Windows +
WSL), który nie przyjmuje połączeń przychodzących. Dzięki temu można zdalnie
uruchamiać komendy i czytać/edytować pliki (`.claude`, projekt `ai_first`) bez
wklejania configów do czatu. Alternatywa dla tunelu zwrotnego SSH.

## Stan wyjściowy (zmierzony 2026-11-10)

- Serwer: `10.50.13.1/24`, brama `10.50.13.254`; host `10.50.15.1` jest
  routowalny, ale ICMP = 100% loss, a TCP 22/3389/5985/5986/445
  zamknięte/filtrowane — brak dostępu inbound.
- Serwer ma moduł `wireguard.ko` (`CONFIG_WIREGUARD=m`, jądro 6.8.0-137),
  port UDP 51820 wolny, `net.ipv4.ip_forward=1`, Docker 28.5.0.
- `sudo` na serwerze wymaga hasła (brak passwordless sudo).
- Na Windowsie klient WireGuard jest już zainstalowany.
- WSL2 ma własny NAT: SSH bezpośrednio do WSL wymaga portproxy albo korzystania
  z `wsl.exe` na Windowsie.

## Architektura

Hub-and-spoke: `wg0` na serwerze `10.99.0.1/24`, klient Windows
`10.99.0.11/32`. SSH: serwer → `10.99.0.11:22` (OpenSSH Server na Windowsie);
rzeczy w WSL uruchamiane przez `wsl.exe -e bash -lc "..."`.

## Adresacja i routing

- Sieć WG: `10.99.0.0/24` (nie koliduje z `10.50.x`, `10.140.x`, `172.x`).
- Klient: `AllowedIPs = 10.99.0.0/24` (+ opcjonalnie `10.50.13.1/32`), **nie**
  `0.0.0.0/0` — obecne trasy użytkownika (`10.50.15.x` itd.) zostają nietknięte.
- `wg-quick` przypina trasę do endpointu (`10.50.13.1`) przez fizyczną bramę,
  więc nie ma pętli routingu.
- `PersistentKeepalive = 25` (klient za NAT-em).
- Endpoint `10.50.13.1:51820` jest w tej samej sieci LAN, więc nie trzeba
  przekierowań portów na routerze (inaczej dopiero przy dostępie z internetu).

## Szkice konfiguracji

Serwer (`/etc/wireguard/wg0.conf`, private key 600, poza repo):

```ini
[Interface]
Address = 10.99.0.1/24
ListenPort = 51820
PrivateKey = <klucz serwera>

[Peer]
# windows-15-1
PublicKey = <klucz publiczny klienta>
AllowedIPs = 10.99.0.11/32
```

Klient (Windows, aplikacja WireGuard):

```ini
[Interface]
PrivateKey = <klucz klienta>
Address = 10.99.0.11/32
DNS =

[Peer]
PublicKey = <klucz publiczny serwera>
AllowedIPs = 10.99.0.0/24
Endpoint = 10.50.13.1:51820
PersistentKeepalive = 25
```

Klucze generuje się lokalnie: `wg genkey | tee private | wg pubkey > public`.
Do drugiej strony trafia **tylko publiczny**. Plik planu nie zawiera kluczy.

## Do zrobienia (kolejność)

1. **Klucze**: publiczny klienta z aplikacji Windows + para wygenerowana na
   serwerze.
2. **Hub — wybrać wariant:**
   - **A. systemowy** (czystszy na dłużej): `sudo apt install -y wireguard`,
     `wg0.conf` do `/etc/wireguard/`, `sudo systemctl enable --now wg-quick@wg0`.
     Sprawdzić `sudo ufw status` i ewentualnie `sudo ufw allow 51820/udp`.
   - **B. kontener** (bez sudo, do zarządzania z tej sesji):
     `docker run -d --name wg --network host --cap-add NET_ADMIN
     --cap-add SYS_MODULE -v /lib/modules:/lib/modules -v <cfg>:/config
     linuxserver/wireguard` lub własny obraz. Minus: trzeba pilnować
     restartów i konfiguracji.
3. **Windows** (PowerShell jako administrator):

   ```powershell
   Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0
   Start-Service sshd; Set-Service -Name sshd -StartupType Automatic
   New-NetFirewallRule -Name "SSH-WG" -Direction Inbound -Protocol TCP `
     -LocalPort 22 -RemoteAddress 10.99.0.0/24 -Action Allow
   ```

4. **Klucz SSH serwera** → Windows:
   - konto administratora: `C:\ProgramData\ssh\administrators_authorized_keys`
     + ACL (`icacls ... /inheritance:r /grant "Administrators:F" /grant "SYSTEM:F"`),
   - zwykłe konto: `%USERPROFILE%\.ssh\authorized_keys`.
5. **Test**: `wg show`, `ping 10.99.0.11`, `ssh <user>@10.99.0.11`, potem
   `wsl.exe -e bash -lc "hostname"` i odczyt `~/.claude/settings.json` w WSL.
6. **Opcjonalnie** bezpośredni SSH do WSL: `sshd` w WSL + `netsh interface
   portproxy` (`connectaddress` = IP WSL, zmienia się po restarcie) albo
   mirrored networking w Windows 11 22H2+.

## Wariant awaryjny bez VPN

Tunel zwrotny: na kliencie `ssh -N -R 2222:localhost:22 ubuntusrv2@10.50.13.1`,
na serwerze `ssh -p 2222 <user>@localhost`. Działa od ręki, ale żyje tylko
z otwartym poleceniem i nie daje stałej adresacji.

## Bezpieczeństwo

- Tylko klucze (WireGuard + SSH), żadnych haseł.
- Firewall SSH wyłącznie z `10.99.0.0/24`.
- Wąskie `AllowedIPs` (bez full-tunelu) — brak wpływu na ruch i trasy klienta.
- Private keys z prawami 600, poza repo; dokument ich nie zawiera.
- Hub wystawia tylko UDP 51820; SSH pozostaje wewnątrz sieci WG.

## Decyzje otwarte

- [ ] hub: systemowy `wg-quick` czy kontener Docker,
- [ ] `sudo ufw status` na serwerze (czy UDP 51820 przejdzie),
- [ ] public key klienta (Windows),
- [ ] czy potrzebny bezpośredni SSH do WSL (portproxy), czy wystarczy `wsl.exe`,
- [ ] kolejne maszyny do dodania (adresacja `10.99.0.1x`).
