"""Add SRS monitoring to the existing cluster. Run on auction-prod-01.

Existing configuration is backed up on the host, never printed or downloaded.
Updates use resourceVersion preconditions; existing jobs/dashboards are retained.
"""
import copy
import json
import pathlib
import subprocess
import time
import urllib.request
import yaml

K = ['sudo', '-n', 'k3s', 'kubectl']
NS = 'auction-observability'
def run(args, data=None):
    return subprocess.run(K + args, input=data, text=True, capture_output=True, check=True).stdout
def get(kind, name):
    return json.loads(run(['-n', NS, 'get', kind, name, '-o', 'json']))
def patch(kind, original, operations):
    ops = [{'op': 'test', 'path': '/metadata/resourceVersion',
            'value': original['metadata']['resourceVersion']}] + operations
    run(['-n', NS, 'patch', kind, original['metadata']['name'], '--type=json',
         '--patch-file=/dev/stdin'], json.dumps(ops))
def http(url):
    return json.load(urllib.request.urlopen(url, timeout=8))

backup = pathlib.Path.home() / 'srs-cloud-migration' / ('backup-' + time.strftime('%Y%m%d-%H%M%S'))
backup.mkdir(parents=True, mode=0o700)
prom = get('cm', 'prometheus-prometheus')
dash = get('cm', 'grafana-dashboard')
grafana = get('deployment', 'grafana')
for name, obj in [('prometheus', prom), ('dashboards', dash), ('grafana', grafana)]:
    (backup / (name + '.json')).write_text(json.dumps(obj))

config = yaml.safe_load(prom['data']['prometheus.yml'])
original_jobs = copy.deepcopy(config['scrape_configs'])
job = {'job_name': 'srs-private', 'scrape_interval': '15s',
       'static_configs': [{'targets': ['srs.srs-streaming.svc.cluster.local:9972']}]}
previous_srs = [j for j in original_jobs if j['job_name'] == job['job_name']]
if previous_srs and previous_srs != [job]:
    raise RuntimeError('Existing SRS job differs; inspect before replacing.')
if not previous_srs:
    config['scrape_configs'].append(job)
new_config = yaml.safe_dump(config, sort_keys=False)
prom_deploy = get('deployment', 'prometheus')
selector = ','.join(k + '=' + v for k, v in prom_deploy['spec']['selector']['matchLabels'].items())
prom_pod = json.loads(run(['-n', NS, 'get', 'pods', '-l', selector, '-o', 'json']))['items'][0]['metadata']['name']
stage = '/tmp/srs-prometheus-check.yml'
run(['-n', NS, 'exec', '-i', prom_pod, '--', 'sh', '-c', 'cat > ' + stage], new_config)
run(['-n', NS, 'exec', prom_pod, '--', 'promtool', 'check', 'config', stage])
patch('cm', prom, [{'op': 'replace', 'path': '/data/prometheus.yml', 'value': new_config}])
subpath = any(m.get('subPath') == 'prometheus.yml'
              for c in prom_deploy['spec']['template']['spec']['containers']
              for m in c.get('volumeMounts', []))
if subpath:
    # A ConfigMap mounted with subPath never refreshes in the running container.
    # Recreate only this Pod; the Deployment and persistent TSDB volume remain.
    run(['-n', NS, 'delete', 'pod', prom_pod, '--wait=true', '--timeout=60s'])
    run(['-n', NS, 'rollout', 'status', 'deployment/prometheus', '--timeout=180s'])
    prom_pod = json.loads(run(['-n', NS, 'get', 'pods', '-l', selector, '-o', 'json']))['items'][0]['metadata']['name']
deadline = time.monotonic() + 180
while time.monotonic() < deadline:
    mounted = run(['-n', NS, 'exec', prom_pod, '--', 'cat', '/etc/prometheus/prometheus.yml'])
    if mounted == new_config:
        break
    time.sleep(3)
else:
    raise RuntimeError('Prometheus ConfigMap did not refresh. Backup: ' + str(backup))
run(['-n', NS, 'exec', prom_pod, '--', 'kill', '-HUP', '1'])
prom_ip = get('service', 'prometheus')['spec']['clusterIP']
deadline = time.monotonic() + 45
while time.monotonic() < deadline:
    loaded = yaml.safe_load(http(f'http://{prom_ip}:9090/api/v1/status/config')['data']['yaml'])
    names = [j['job_name'] for j in loaded['scrape_configs']]
    if all(j['job_name'] in names for j in original_jobs) and 'srs-private' in names:
        break
    time.sleep(2)
else:
    raise RuntimeError('Prometheus reload did not retain the expected jobs.')

source = {'type': 'prometheus', 'uid': 'auction-prometheus'}
panels = []
for idx, (title, expr, unit) in enumerate([
    ('SRS exporter available', 'up{job="srs-private"}', 'short'),
    ('Receive bitrate', 'rate(srs_receive_bytes_total{job="srs-private"}[2m])*8', 'bps'),
    ('Send bitrate', 'rate(srs_send_bytes_total{job="srs-private"}[2m])*8', 'bps'),
    ('Active streams', 'srs_streams{job="srs-private"}', 'short'),
    ('Connected clients', 'srs_clients{job="srs-private"}', 'short'),
]):
    panels.append({'id': idx+1, 'type': 'timeseries', 'title': title, 'datasource': source,
                   'gridPos': {'x': 0, 'y': idx*8, 'w': 24, 'h': 8},
                   'targets': [{'refId': 'A', 'expr': expr}],
                   'fieldConfig': {'defaults': {'unit': unit}, 'overrides': []}})
dashboard = {'uid': 'srs-private-streaming', 'title': 'SRS Private Streaming', 'schemaVersion': 39,
             'version': 1, 'tags': ['SRS', 'SRT'], 'timezone': 'browser', 'refresh': '15s',
             'time': {'from': 'now-1h', 'to': 'now'}, 'panels': panels}
key = 'srs-private-streaming.json'
patch('cm', dash, [{'op': 'add', 'path': '/data/' + key, 'value': json.dumps(dashboard)}])
volumes = grafana['spec']['template']['spec']['volumes']
index = next(i for i, v in enumerate(volumes) if v.get('configMap', {}).get('name') == 'grafana-dashboard')
items = volumes[index]['configMap'].get('items')
if items is not None and not any(i['key'] == key for i in items):
    patch('deployment', grafana, [{'op': 'add',
        'path': f'/spec/template/spec/volumes/{index}/configMap/items/-', 'value': {'key': key, 'path': key}}])
    run(['-n', NS, 'rollout', 'status', 'deployment/grafana', '--timeout=180s'])
after = get('cm', 'grafana-dashboard')['data']
assert all(after[k] == v for k, v in dash['data'].items() if k != key), 'Existing dashboard changed'
final_config = yaml.safe_load(get('cm', 'prometheus-prometheus')['data']['prometheus.yml'])
assert all(j in final_config['scrape_configs'] for j in original_jobs), 'Existing scrape job changed'
targets = http(f'http://{prom_ip}:9090/api/v1/targets')['data']['activeTargets']
print(json.dumps({'backup': str(backup), 'jobs': names, 'dashboards_preserved': len(dash['data']),
                  'targets': [{'job': t['labels'].get('job'), 'health': t['health']} for t in targets]}))
