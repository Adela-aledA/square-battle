# Nasazení na Kubernetes

Běží na `rancher.kube.sspu-opava.cz` (k3s, 3 nodů), namespace `square-game`,
ingress-nginx, TLS od `ClusterIssuer/letsencrypt-prod`.

Hra jede na https://square-battle.kube.sspu-opava.cz

## Jak na to

Image staví GitHub Action `.github/workflows/docker.yml` při pushi na `main`,
výsledek je `ghcr.io/adela-aleda/square-battle`.

```sh
git push origin main                       # spustí build image
kubectl apply -f k8s/
kubectl -n square-game rollout status deployment/square-battle
```

Rychlejší cyklus bez CI — postavit a pushnout image lokálně:

```sh
docker build -t ghcr.io/adela-aleda/square-battle:latest .
echo <PAT s write:packages> | docker login ghcr.io -u <účet> --password-stdin
docker push ghcr.io/adela-aleda/square-battle:latest
kubectl -n square-game rollout restart deployment/square-battle
```

### Pull secret

GHCR balíček je private, takže deployment používá `imagePullSecrets: ghcr-pull`.
Vytvoří se z příkazu, token se nemá dostat do gitu:

```sh
kubectl create secret docker-registry ghcr-pull \
  --docker-server=ghcr.io --docker-username=<účet> \
  --docker-password=<PAT s write:packages> -n square-game
```

Jde odstranit: v nastavení balíčku na GitHubu přepnout viditelnost na public a
v `deployment.yaml` smazat blok `imagePullSecrets`.

## Proč ty manifesty vypadají jak vypadají

Hra nemá databázi — všechny místnosti žijí jen v paměti procesu (`rooms` v
`app.py`) a o časovače kol se stará `socketio.start_background_task`. Odtud:

- `replicas: 1` a `strategy: Recreate` ve Deploymentu. Víc replik by si
  rozšplíchlo místnosti, RollingUpdate by je připravil o rozehrané partie.
  Restart podu = partie jsou ty tam.
- `sessionAffinity: ClientIP` na Service, aby jeden hráč zůstal u jednoho podu.
- `ClusterIP`, ne `LoadBalancer`: nody nemají External-IP, LB by visel v Pending.

### Ingress

`ingressClassName: nginx` je tu proto, že controller je F5 NGINX Ingress
(matoucí název — napovídají o tom API skupiny `k8s.nginx.org` a
`appprotect.f5.com`, Traefik tu není). Důsledky, které se musí v manifestu
objevit správně:

- WebSocket se u Ingressu musí zapnout `nginx.org/websocket-services` a
  `nginx.org/proxy-http-version: "1.1"`. Bez toho se handshake v aplikaci
  rozbije s „Invalid websocket upgrade" a klient spadne na long polling.
  Pozor, anotace `nginx.ingress.kubernetes.io/*` od kubernetes/ingress-nginx
  tenhle controller ignoruje.
- Jméno TLS secretu (`square-battle.kube.sspu-opava.cz-tls`) diktuje
  cert-manager, ne manifest. Webhook v clusteru dodá anotaci
  `kubernetes.io/tls-acme` a jméno secretu přepíše, takže ho musí manifest
  zrcadlit — jinak ingress-nginx hlásí „TLS secret is invalid".

## Ověření

```sh
kubectl -n square-game get pod,svc,ingress,certificate
curl -k https://square-battle.kube.sspu-opava.cz/health
```

Projde celou hru dvěma klienty — ověří i WebSocket přes ingress:

```sh
pip install "python-socketio[client]"
python3 k8s/smoke_test.py                                              # websocket
python3 k8s/smoke_test.py https://square-battle.kube.sspu-opava.cz polling
```

## Úklid

```sh
kubectl delete -f k8s/
```

## Až budeš chtít víc než jednu repliku

Přidat Redis a napojit na něj Flask-SocketIO, pak teprve zvyšovat repliky:

```python
socketio = SocketIO(app, cors_allowed_origins="*",
                    client_manager=RedisManager("redis://redis:6379/0"))
```
