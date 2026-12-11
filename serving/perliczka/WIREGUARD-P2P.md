# WireGuard punkt-w-punkt: serwer ↔ 10.50.11.1

Data: 2026-11-27. Status: **serwer postawiony, tunel jeszcze nie zestawiony**
(handshake blokowany przez UFW na porcie UDP 51820). Wracamy do tego później.
Plan hub-and-spoke (dla innych maszyn) jest w [WIREGUARD-VPN.md](WIREGUARD-VPN.md).

## Topologia i adresacja

- serwer: `10.50.13.1` (LiteLLM/DeepSeek host), WG `10.99.0.1/32`
- klient: `10.50.11.1`, WG `10.99.0.2/32`
- endpoint klienta: `10.50.13.1:51820/udp`
- tylko p2p: `AllowedIPs` po obu stronach `/32` (bez routowania LAN-ów;
  istniejące trasy klienta nietknięte)

## Klucze (tylko publiczne; prywatne poza repo)

- serwer public: `vvqYmms/XCI28f2/UZzBnVqQzBPjpMHzW5jTaVShHhA=`
- klient public: `hFDk9OfWxikEREPK1DqCOzeVEuNHKxWvNrFfjrvuLFQ=`
- serwer private: `/home/ubuntusrv2/wireguard/server.key` (mode 600)
- klient private: zostaje na maszynie klienta

## Co jest po stronie serwera

Pliki:

```
/home/ubuntusrv2/wireguard/server.key          # 600
/home/ubuntusrv2/wireguard/server.pub
/home/ubuntusrv2/wireguard/wg0.conf            # 600, peer klienta już wpisany
/home/ubuntusrv2/wireguard/wg0.conf.template   # szablon z <CLIENT_PUBLIC_KEY>
/home/ubuntusrv2/wireguard/docker/Dockerfile   # alpine + wireguard-tools + iproute2
/home/ubuntusrv2/wireguard/docker/entry.sh     # wg-quick up /config/wg0.conf; sleep infinity
```

Obraz: `wg-p2p:latest` (lokalnie zbudowany). Kontener:

```bash
docker run -d --name wg-p2p --restart unless-stopped \
  --network host --cap-add NET_ADMIN --cap-add SYS_MODULE \
  -v /lib/modules:/lib/modules \
  -v /home/ubuntusrv2/wireguard:/config \
  wg-p2p:latest
```

Stan po starcie:

- moduł `wireguard` załadowany (`lsmod`), UDP 51820 nasłuchuje na `0.0.0.0`,
- `wg0` UP, `10.99.0.1/32`, MTU 1420,
- trasa `10.99.0.2/32 dev wg0`,
- peer klienta zarejestrowany, ale **handshake jeszcze nie wystąpił**
  (`wg show` bez latest handshake/endpoint).

## Konfiguracja klienta

```ini
[Interface]
PrivateKey = <prywatny klucz klienta>
Address = 10.99.0.2/32

[Peer]
PublicKey = vvqYmms/XCI28f2/UZzBnVqQzBPjpMHzW5jTaVShHhA=
Endpoint = 10.50.13.1:51820
AllowedIPs = 10.99.0.1/32
PersistentKeepalive = 25
```

## Blocker: UFW na serwerze

UFW ma domyślne `INPUT DROP`, a w `ufw-user-input` **nie ma reguły dla
UDP 51820** (są TCP 22/3389/8000/3000/5201 z 10.50.11.1). Dlatego pakiet
handshake nie dochodzi.

Naprawa na serwerze:

```bash
sudo ufw allow from 10.50.11.1 to any port 51820 proto udp
# szerzej: sudo ufw allow 51820/udp
```

Po regule: przełączyć tunel na kliencie (off/on) albo poczekać na keepalive.

## Weryfikacja

```bash
docker exec wg-p2p wg show        # latest handshake, endpoint, transfer
ping 10.99.0.2                    # z serwera; ICMP może blokować firewall klienta
```

Pierwszy `ping` przed handshakiem kończy się `sendmsg: Destination address
required` — peer nie ma jeszcze endpointu; to normalne, nie błąd trasy.

## Uwagi / TODO

1. Po dodaniu reguły UFW sprawdzić handshake; jeśli nadal brak — zweryfikować,
   czy klient używa klucza prywatnego odpowiadającego publicznemu
   `hFDk9OfW…` (a nie nowego, wygenerowanego przez aplikację).
2. Do przenoszenia plików **serwer → klient**: na kliencie musi działać sshd
   i firewall musi wpuścić `10.99.0.1:22`.
3. W drugą stronę plik 7z można wgrać bez VPN: UFW już dopuszcza TCP 22
   z `10.50.11.1`, więc `scp` na `ubuntusrv2@10.50.13.1` działa (hasło/klucz).
4. Kontener ma `--network host`: `wg0` żyje w przestrzeni hosta. Po
   `docker stop` interfejs nie znika; przy ponownym starcie może wystąpić
   konflikt `ip link add wg0` (EXISTS). Docelowo entrypoint powinien najpierw
   wykonać `wg-quick down`, albo przejść na systemowy `wg-quick@wg0`
   (`sudo apt install wireguard`, `systemctl enable --now wg-quick@wg0`).
5. Kluczy prywatnych nie commitować; ten plik zawiera tylko publiczne.
