"""ICT_GATEWAY_TEST_BIN points at `go test -c` output in ../windows."""
import hmac
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import queue
import time
from urllib.request import Request, urlopen

import paho.mqtt.client as mqtt
import pytest

TOKEN = 'local-integration-bearer-123456789012345678'


def port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def wait_for(f):
    for _ in range(120):
        try:
            if f(): return
        except OSError:
            pass
        time.sleep(0.1)
    raise AssertionError('timed out waiting for local service')


HARDWARE = 'N01-02aabbcc0006'
TEST_ROOT = bytes(range(32))
LABEL = f"{int.from_bytes(hmac.digest(TEST_ROOT, ('label-v1/' + HARDWARE).encode(), 'sha256')[:4], 'big') % 100_000_000:08d}"


def wire_id(device):
    auth_key = hmac.digest(TEST_ROOT, b'node-auth-v1', 'sha256').hex().encode()
    tag = hmac.digest(auth_key, f'mqtt-id-v1/{HARDWARE}/{device}'.encode(), 'sha256')[:16].hex()
    return f'{HARDWARE}.{tag}.{device}'


def send(port_number, topic, payload, password='local-only', qos=1, client_id=None):
    client_id = client_id or wire_id(payload['device_id'])
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id, protocol=mqtt.MQTTv311)
    client.username_pw_set('bench',password)
    ready = threading.Event(); accepted = []
    def connected(client, userdata, flags, reason, props):
        accepted.append(not reason.is_failure); ready.set()
    client.on_connect = connected
    client.connect('127.0.0.1',port_number)
    client.loop_start()
    try:
        assert ready.wait(3)
        if accepted[0]: client.publish(topic,json.dumps(payload),qos=qos).wait_for_publish(3)
        return accepted[0]
    finally:
        client.disconnect(); client.loop_stop()


def verify_buzzer_roundtrip(port_number, base, device):
    prefix = "zhifang/field-alarm/"
    state_topic = prefix + device + "/state"
    mute_topic = prefix + device + "/mute"
    episode = "4" * 32
    received = queue.Queue()
    subscriptions = queue.Queue()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=wire_id(device), protocol=mqtt.MQTTv311)
    client.username_pw_set("bench", "local-only")
    client.on_connect = lambda c, *_: c.subscribe([(mute_topic, 0), (prefix + "+/mute", 0)])
    client.on_subscribe = lambda c, u, mid, reasons, props: subscriptions.put([r.value for r in reasons])
    client.on_message = lambda c, u, msg: received.put((msg.topic, msg.payload, msg.retain))
    admin = {"Authorization": "Bearer test-admin", "Content-Type": "application/json"}

    def fetch(path, body=None):
        request = Request(base + "/field-alarms" + path, headers=admin,
                          data=json.dumps(body).encode() if body is not None else None)
        with urlopen(request, timeout=2) as response:
            return json.load(response)

    def state_is(status):
        items = fetch("")["items"]
        return len(items) == 1 and items[0]["status"] == status

    client.connect("127.0.0.1", port_number)
    client.loop_start()
    try:
        assert subscriptions.get(timeout=3) == [0, 128]
        client.publish(mute_topic, "MUTE " + episode, qos=0).wait_for_publish(2)
        with pytest.raises(queue.Empty):
            received.get(timeout=0.25)
        client.publish(state_topic, "A " + episode, qos=0).wait_for_publish(2)
        wait_for(lambda: state_is("sounding"))
        assert fetch("")["events"][0]["episode"] == episode
        assert fetch(f"/mini/{device}/mute", {"episode": episode})["status"] == "pending"
        assert received.get(timeout=4) == (mute_topic, ("MUTE " + episode).encode(), False)
        assert state_is("pending")
        client.publish(state_topic, "M " + episode, qos=0).wait_for_publish(2)
        wait_for(lambda: state_is("muted"))
        client.publish(state_topic, "I", qos=0).wait_for_publish(2)
        wait_for(lambda: fetch("")["items"] == [])
        assert len(fetch("")["events"]) == 1
    finally:
        client.disconnect()
        client.loop_stop()


@pytest.mark.skipif(not os.environ.get('ICT_GATEWAY_TEST_BIN'), reason='compile the Go test harness first')
@pytest.mark.parametrize('bound',[False,True])
def test_mqtt_offline_restart_upload(tmp_path,bound):
    mqtt_port, api_port = port(), port(); assert mqtt_port!=api_port
    base = f'http://127.0.0.1:{api_port}/api/v1/edge'
    sample = json.loads((Path(__file__).parents[1]/'windows/software-probe.json').read_text())
    if bound: sample['device_id'] = HARDWARE
    key_id = f"radio-A|{HARDWARE}|{sample['device_id']}"
    topic=f"zhifang/v2/{sample['site_id']}/{sample['device_id']}/telemetry"
    env={**os.environ, 'ICT_TEST_MQTT':f'127.0.0.1:{mqtt_port}', 'ICT_TEST_URL':base+'/telemetry','ICT_TEST_STORE':str(tmp_path),'EDGE_DATA_DIR':str(tmp_path),'EDGE_TOKEN':TOKEN}
    env['ICT_TEST_KEY']=TOKEN
    if bound:
        from field_keys import FieldStore
        from management import issue
        store=FieldStore(tmp_path/'field_gateways.sqlite3')
        store.initialize()
        with store.connection() as db:
            db.execute('INSERT INTO sites(site,name) VALUES(?,?)',(sample['site_id'],'test'))
            key=issue(db,dict(gateway='mini',site=sample['site_id'],permissions=['upload','heartbeat','read','alarm']),'test')
        env.update(ICT_TEST_KEY=key['key'],ICT_TEST_GATEWAY='mini',ICT_TEST_SITE=sample['site_id'],EDGE_ADMIN='test-admin')
    def command(proc, **data):
        proc.stdin.write(json.dumps(data)+'\n');proc.stdin.flush()
    def observe(proc, predicate):
        start=time.monotonic()
        while time.monotonic()-start<8:
            try:
                if predicate(proc.updates.get(timeout=.5)):return
            except queue.Empty: pass
        raise AssertionError('missing management snapshot')
    def stop(proc):
        command(proc,Action='stop'); proc.wait(timeout=8)
    def edge():
        proc=subprocess.Popen([env['ICT_GATEWAY_TEST_BIN'],'-test.run','^TestEdgeHarness$'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1,env=env)
        updates=queue.Queue()
        def reader():
            for line in proc.stdout:
                if line.startswith('@field '): updates.put(json.loads(line[7:]))
        threading.Thread(target=reader,daemon=True).start()
        proc.updates=updates
        def listening():
            with socket.create_connection(('127.0.0.1',mqtt_port),0.2): return True
        wait_for(listening)
        command(proc, Action='peers', Peers=[dict(ID='radio-A', Local='127.0.0.1', Remote='127.0.0.1')]); time.sleep(.15)
        return proc
    def read():
        with urlopen(Request(base+'/status',headers={'Authorization':'Bearer '+env['ICT_TEST_KEY']}),timeout=2) as response: return json.load(response)
    gateway=edge(); api=None
    try:
        assert not send(mqtt_port,topic,sample,'invalid')
        assert not send(mqtt_port,topic,dict(sample,seq=10),qos=0)
        observe(gateway,lambda s:s['Pending']==0 and any(d['Decision']=='pending' for d in s['Devices']))
        command(gateway,Action='approved',Key=key_id,Code='99999999')
        observe(gateway,lambda s:any(d.get('Failed')==1 and d['Decision']=='pending' for d in s['Devices']))
        command(gateway,Action='approved',Key=key_id,Code=LABEL)
        observe(gateway,lambda s:any(d['Decision']=='approved' for d in s['Devices']))
        assert send(mqtt_port,topic.replace('/'+sample['device_id']+'/', '/ANOTHER-NODE/'), dict(sample,seq=9),qos=0)
        assert send(mqtt_port,topic,sample,qos=0)  # firmware QoS
        assert send(mqtt_port,topic,dict(sample,seq=2))  # PUBACK follows durable local write
        stop(gateway); assert gateway.returncode==0
        api=subprocess.Popen([sys.executable,'-m','uvicorn','gateway_api:factory','--factory','--host','127.0.0.1','--port',str(api_port)],env=env)
        wait_for(lambda:read()['count']==0);gateway=edge()
        wait_for(lambda:read()['count']==2);assert read()['last_uploaded']['payload']['seq']==2
        assert send(mqtt_port,topic,sample);assert send(mqtt_port,topic,dict(sample,seq=3));wait_for(lambda:read()['count']==3)
        assert read()['last_uploaded']['payload']['soil']==sample['soil']
        if bound:
            def online():
                with urlopen(Request(base+'/console',headers={'Authorization':'Bearer test-admin'}),timeout=2) as response:
                    return json.load(response)['gateways'][0]['online']
            wait_for(online)
            verify_buzzer_roundtrip(mqtt_port, base, sample['device_id'])
        command(gateway,Action='blocked',Key=key_id)
        observe(gateway,lambda s:any(d['Decision']=='blocked' for d in s['Devices']))
        assert not send(mqtt_port,topic,dict(sample,seq=4)); assert read()['count']==3
        command(gateway,Action='approved',Key=key_id,Code=LABEL)
        observe(gateway,lambda s:any(d['Decision']=='approved' for d in s['Devices']))
        assert send(mqtt_port,topic,dict(sample,seq=5)); wait_for(lambda:read()['count']==4)
        command(gateway,Action='peers',Peers=[]);time.sleep(.15)
        assert not send(mqtt_port,topic,sample)
    finally:
        if gateway.poll() is None: stop(gateway)
        if api is not None: api.terminate();api.wait(timeout=8)
