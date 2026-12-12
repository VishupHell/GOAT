#!/bin/sh
# All external tools/images/databases must already be cached for --full.
set -eu
cd "$(dirname "$0")/.."
PYTHON=${PYTHON:-python3}
mkdir -p evidence/raw
"$PYTHON" -m unittest discover -s tests -v > evidence/raw/sqlite-tests.txt 2>&1
"$PYTHON" -m ruff check app tests checks migrations/versions/ek3_auth.py
"$PYTHON" -m bandit -r app --exit-zero -f json -o evidence/raw/sast.json
"$PYTHON" - <<'PY'
import json
findings = json.load(open('evidence/raw/sast.json'))['results']
# B106 mistakes the public protocol name for a hardcoded credential (F-04).
unexpected = [r for r in findings if not (
    r['test_id'] == 'B106' and r['filename'] == 'app/auth.py'
    and r['issue_text'] == "Possible hardcoded password: 'Bearer'")]
if unexpected:
    raise SystemExit('Unreviewed SAST findings: ' + str(unexpected))
PY
[ "${1:-}" = "--full" ] || exit 0
gitleaks git . --log-opts=--all --redact --no-banner --report-format json --report-path evidence/raw/secrets.json
trivy fs --offline-scan --skip-db-update --scanners vuln --skip-dirs .git --skip-dirs evidence \
    --format json --output evidence/raw/sca.json .
docker build --pull=false --network=none -t goat-ek3:local . > evidence/raw/build.txt 2>&1
trivy image --image-src docker --offline-scan --skip-db-update --scanners vuln \
    --format json --output evidence/raw/image.json goat-ek3:local
trivy image --image-src docker --offline-scan --skip-db-update --format cyclonedx \
    --output evidence/raw/sbom.cdx.json goat-ek3:local

run_id="goat-ek3-$$"
network="$run_id-net"; database="$run_id-db"; api="$run_id-api"; zap="$run_id-zap"
cleanup() {
    docker logs "$zap" > evidence/raw/zap-startup.txt 2>&1 || true
    docker rm -f "$zap" "$api" "$database" >/dev/null 2>&1 || true
    docker network rm "$network" >/dev/null 2>&1 || true
}
trap cleanup EXIT HUP INT TERM
docker network create --internal "$network" >/dev/null
docker run -d --pull=never --name "$database" --network "$network" --network-alias db \
    --memory=192m --cpus=0.5 --tmpfs /var/lib/postgresql/data:rw,size=192m \
    -e POSTGRES_USER=goat -e POSTGRES_PASSWORD=local-test-password \
    -e POSTGRES_DB=goat postgres:16-bookworm@sha256:cd0e9518bda5f2ea667ff84d22795d089720c883f288e215d97ce57437e8ef37 \
    -c shared_buffers=16MB -c max_connections=20 >/dev/null
ready=false
for i in 1 2 3 4 5 6 7 8 9 10; do
    if docker exec "$database" pg_isready -U goat -d goat >/dev/null 2>&1; then ready=true; break; fi
    sleep 1
done
[ "$ready" = true ] || exit 1
docker run --rm --pull=never --network "$network" --memory=192m --cpus=1 \
    -v "$PWD:/work:ro" -w /work --entrypoint python \
    -e DATABASE_URL=postgresql+psycopg://goat:local-test-password@db:5432/goat goat-ek3:local \
    -m unittest discover -s tests -p 'test_[ap]*.py' -v > evidence/raw/postgres-tests.txt 2>&1
docker run -d --pull=never --name "$api" --network "$network" --network-alias goat-ek3-api \
    --memory=192m --cpus=0.5 --read-only --tmpfs /tmp:rw,size=32m \
    --cap-drop=ALL --security-opt no-new-privileges:true \
    -e DATABASE_URL=postgresql+psycopg://goat:local-test-password@db:5432/goat goat-ek3:local >/dev/null
docker run -d --pull=never --name "$zap" --network "$network" --memory=640m --cpus=1 \
    --entrypoint zap.sh ghcr.io/zaproxy/zaproxy@sha256:d0fa70b1d435b883ed66ab97f8b50a5406dc75e9fbaeef80a8884293c8f9437c \
    -Xmx384m -daemon -host 0.0.0.0 -port 8080 \
    -config api.disablekey=true -config 'api.addrs.addr.name=.*' -config api.addrs.addr.regex=true \
    -config autoupdate.checkOnStart=false -config autoupdate.downloadNewRelease=false \
    -config autoupdate.installAddonUpdates=false >/dev/null
ready=false
for i in $(seq 1 45); do
    if docker exec "$zap" python3 -c 'from urllib.request import urlopen; urlopen("http://127.0.0.1:8080/JSON/core/view/version/", timeout=1)' 2>/dev/null; then
        ready=true; break
    fi
    sleep 1
done
[ "$ready" = true ] || exit 1
docker cp checks/dast.py "$zap:/tmp/dast.py"
docker exec "$zap" python3 /tmp/dast.py --proxy http://127.0.0.1:8080 --output /tmp/goat-reports
docker cp "$zap:/tmp/goat-reports/." evidence/raw/
docker inspect "$api" --format '{{json .HostConfig}}' > evidence/raw/container-config.json
docker image inspect goat-ek3:local --format '{{.Id}}' > evidence/raw/image-id.txt
"$PYTHON" - <<'PY'
import hashlib, json, pathlib, subprocess
files = [p for d in ('app', 'migrations', 'tests', 'checks', '.github') for p in pathlib.Path(d).rglob('*')
         if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc']
files += [pathlib.Path(p) for p in ('Dockerfile', 'requirements.txt', 'requirements.in', 'requirements-dev.txt', 'run.sh', 'docker-compose.yml')]
manifest = {'source_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
            'sha256': {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(files)}}
pathlib.Path('evidence/raw/manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
PY
echo 'All checks finished. Review image.json and dast.json before a release decision.'
