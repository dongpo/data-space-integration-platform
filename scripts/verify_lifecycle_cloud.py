"""Exercise the isolated workbench fixture through its HTTP interface; no tokens printed."""
import hashlib
import json
import re
import time
import urllib.request
from pathlib import Path

BASE = 'http://127.0.0.1:8082'
html = urllib.request.urlopen(BASE, timeout=20).read().decode()
csrf = re.search("const csrf='([^']+)'", html).group(1)

def api(path, payload=None):
    req = urllib.request.Request(BASE + path,
        data=None if payload is None else json.dumps(payload).encode(),
        headers={'Content-Type': 'application/json', 'X-Demo-Token': csrf})
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.load(response)

def access():
    api('/api/access', {})
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        state = api('/api/state')
        if not state['busy']:
            return state
        time.sleep(1)
    raise AssertionError('Access timed out')

def delivered(state):
    assert state['phase'] == 'delivered', {k: state[k] for k in ('phase', 'error')}
    assert state['bytes'] > 0 and state['records']
    assert all('TMSEventID' in record for record in state['records'])
    reports = state['receipt']['reports']
    assert {r['reporter_type'] for r in reports} == {'PROVIDER', 'CONSUMER'}
    assert len({r['payload_hash'] for r in reports}) == 1
    assert all(int(r['bytes_transferred']) == state['bytes'] for r in reports)
    return {k: state[k] for k in ('agreement', 'transfer', 'exchange', 'bytes', 'access_time')}

assert not api('/api/state')['busy'], 'Workbench already busy'
result = {'tested_at_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
try:
    contract = api('/api/reset', {})
    assert contract['active'] and contract['expired_at_epoch'] > time.time() + 6*86400
    result['renewed_validity'] = True
    first = access()
    result['before_termination'] = delivered(first)
    print('Initial real TMS transfer and paired audit PASS', flush=True)
    assert not api('/api/terminate', {})['active']
    denied = access()
    assert denied['phase'] == 'denied' and denied['denied'], denied['error']
    assert denied['exchange'] == first['exchange'], 'Denied request created a new exchange'
    assert any('HTTP 403' in e['text'] for e in denied['events'])
    result['terminated_edr_http403'] = True
    print('Existing EDR rejected after termination PASS', flush=True)
    assert api('/api/reset', {})['active']
    reset = api('/api/state')
    assert reset['agreement'] is None and reset['transfer'] is None and reset['receipt'] is None
    second = access()
    result['after_renewal'] = delivered(second)
    for key in ('agreement', 'transfer', 'exchange'):
        assert first[key] != second[key], 'Reused stale ' + key
    third = access()
    result['repeat_access'] = delivered(third)
    assert third['exchange'] != second['exchange']
    result['fresh_agreement_transfer_exchange'] = True
    result['status'] = 'PASS'
    print('Renewed contract, fresh EDC agreement/EDR, repeat access and audits PASS', flush=True)
except Exception as error:
    result.update(status='FAIL', error=str(error))
    raise
finally:
    Path('/opt/tms-edc/logs/lifecycle-regression-20261129.json').write_text(json.dumps(result, indent=2))
