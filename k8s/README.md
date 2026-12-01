# Nasazení na Kubernetes

Cluster: `rancher.kube.sspu-opava.cz` (k3s, 3 nodů), namespace `square-game`,
ingress-nginx, cert-manager s `ClusterIssuer/letsencrypt-prod`.

Hra nemá žádnou databázi — všechny místnosti žijí jen v paměti procesu
(`rooms` v `app.py`). Proto musí zůstat `replicas: 1` a strategie `Recreate`.
Restart podu = všechny rozehrané partie jsou ty tam.

## Jak na to

Image staví GitHub Action `.github/workflows/docker.yml` při pushi na `main`,
výsledek je `ghcr.io/adela-aleda/square-battle` (public, cluster ho natáhne
bez pull secretu).

```sh
git push origin main                       # spustí build image
gh run watch                               # build lze sledovat i tady

kubectl apply -f k8s/
kubectl -n square-game rollout status deployment/square-battle
```

Rychlejší cyklus bez CI — postavit a pushnout image lokálně:

```sh
docker build -t ghcr.io/adela-aleda/square-battle:latest .
echo <PAT s právou write:packages> | docker login ghcr.io -u Adela-aledA --password-stdin
docker push ghcr.io/adela-aleda/square-battle:latest
kubectl -n square-game rollout restart deployment/square-battle
```

## Ověření

```sh
kubectl -n square-game get pod,svc,ingress
curl -i https://square-battle.kube.sspu-opava.cz/health
curl -i 'https://square-battle.kube.sspu-opava.cz/socket.io/?EIO=4&transport=polling'
```

Handshake musí vrátit `0{"sid":...,"upgrades":["websocket"],...}`. Hra sama
vyžaduje aspoň dva hráče, takže ji zkus ve dvou oknech.

Cert manager vydá až po úspěšném HTTP-01 ověření, tedy až když aplikace
běží. Do té doby ingress-nginx hlásí `TLS secret ... is invalid` a HTTPS
nepustí; to je dočasné. Webhook v clusteru nastavil
`ingress.kubernetes.io/ssl-redirect: "false"`, takže ingress sám na HTTPS
nepřesměrovává.

## Úklid

```sh
kubectl delete -f k8s/
```

## Až budeš chtít víc než jednu repliku

Stav je v RAM, takže stačí přidat Redis a přesměrovat Flask-SocketIO na něj:

```python
socketio = SocketIO(app, cors_allowed_origins="*",
                    client_manager=RedisManager("redis://redis:6379/0"))
```

Pak zvýšit `replicas` a nechat `sessionAffinity: ClientIP` na Service, aby
jeden hráč zůstal u jednoho podu.
