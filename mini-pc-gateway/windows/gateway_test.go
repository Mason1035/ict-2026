package main

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	mqtt "github.com/mochi-mqtt/server/v2"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"testing"

	"github.com/mochi-mqtt/server/v2/packets"
	bolt "go.etcd.io/bbolt"
)

// Synthetic factory inputs, including a label with a leading zero.
var testFleet = fieldCredentials{"bench", "local-only", "000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f"}

const testHW = "N01-02aabbcc0006"
const testID = "NODE-01-REAL-TEST"
const testClient = testHW + ".67dfb2130dc9751f115b8858286727d5." + testID
const testCode = "01090545"
const testKey = "physical-one|" + testHW + "|" + testID

type localConn struct{ net.Conn }

func (localConn) LocalAddr() net.Addr {
	return &net.TCPAddr{IP: net.ParseIP("192.168.5.1"), Port: 1883}
}
func (localConn) RemoteAddr() net.Addr {
	return &net.TCPAddr{IP: net.ParseIP("192.168.5.8"), Port: 32001}
}
func TestOfflineRestartReceipts(t *testing.T) {
	path := filepath.Join(t.TempDir(), "spool.db")
	db, err := openStore(path)
	if err != nil {
		t.Fatal(err)
	}
	g := gateway{db: db, wake: make(chan struct{}, 1)}
	a := newAdmissions(db, testFleet)
	g.admissions = a
	c := &mqtt.Client{ID: testClient, Net: mqtt.ClientConnection{Conn: localConn{}}}
	a.updatePeers([]peer{{"physical-one", "192.168.5.1", "192.168.5.8"}})
	if a.connect(c) {
		t.Fatal("unpaired MQTT connection accepted")
	}
	packet := packets.Packet{TopicName: topic, Payload: probePayload}
	if _, err = g.OnPublish(c, packet); err == nil {
		t.Fatal("pending device allowed")
	}
	if err = a.decide(testKey, "approved", testCode); err != nil {
		t.Fatal(err)
	}
	if !a.connect(c) {
		t.Fatal("paired node could not connect")
	}
	if _, err = g.OnPublish(c, packet); err != nil {
		t.Fatal(err)
	}
	if err = db.Close(); err != nil {
		t.Fatal(err)
	}
	db, err = openStore(path)
	if err != nil {
		t.Fatal(err)
	}
	defer db.Close()
	status := 503
	good := false
	srv := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Authorization") != "Bearer test" {
			t.Error("missing token")
		}
		w.WriteHeader(status)
		seq := 12
		if good {
			seq = 1
		}
		fmt.Fprintf(w, `{"status":"duplicate","store":"device","durable":true,"telemetry_id":"x","identity":{"site_id":"NODE01-STAGE23-TEST","device_id":"NODE-01-REAL-TEST","boot_id":999001,"seq":%d}}`, seq)
	}))
	defer srv.Close()
	u := uploader{srv.Client(), srv.URL, "test", db}
	for _, code := range []int{503, 401, 200} {
		status = code
		if ok, err := u.next(context.Background()); err == nil || ok {
			t.Fatal("unconfirmed packet must stay pending", code)
		}
	}
	good = true
	if ok, err := u.next(context.Background()); err != nil || !ok {
		t.Fatal(err)
	}
	g.db = db
	a.db = db
	g.OnPublish(c, packet)
	status = 409
	if ok, err := u.next(context.Background()); err != nil || !ok {
		t.Fatal(err)
	}
	g.OnPublish(c, packets.Packet{TopicName: topic, Payload: []byte("not-json")})
	err = db.View(func(tx *bolt.Tx) error {
		if tx.Bucket(history).Stats().KeyN != 1 || tx.Bucket(pending).Stats().KeyN != 0 || tx.Bucket(rejected).Stats().KeyN != 2 {
			return errors.New("incorrect archive or quarantine counts")
		}
		return nil
	})
	if err != nil {
		t.Fatal(err)
	}
}
func TestProbeReceipt(t *testing.T) {
	srv := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		body, _ := io.ReadAll(r.Body)
		if !json.Valid(body) {
			t.Error("invalid envelope")
		}
		if r.URL.Query().Get("probe") != "true" {
			t.Error("missing probe")
		}
		fmt.Fprint(w, `{"store":"software_probe","durable":true,"status":"duplicate"}`)
	}))
	defer srv.Close()
	client := srv.Client()
	base := client.Transport
	client.Transport = roundTripFunc(func(r *http.Request) (*http.Response, error) {
		target := srv.Listener.Addr().String()
		r.URL.Host = target
		return base.RoundTrip(r)
	})
	if err := checkCloud(client, "test"); err != nil {
		t.Fatal(err)
	}
}

type roundTripFunc func(*http.Request) (*http.Response, error)

func (f roundTripFunc) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }

func TestLabelsAndSignedClient(t *testing.T) {
	if !testFleet.codeMatches(testHW, testCode) {
		t.Fatal("invalid factory vector")
	}
	for _, code := range []string{"1090545", " 01090545", "０１０９０５４５", "82015355"} {
		if testFleet.codeMatches(testHW, code) {
			t.Fatal("accepted incorrect label format or another board's code")
		}
	}
	for _, id := range []string{testHW, testClient + "X", testID, "N01-02aabbcc0001.67dfb2130dc9751f115b8858286727d5." + testID} {
		if _, _, ok := testFleet.deviceFromClient(id); ok {
			t.Fatal("accepted unsigned or altered ID")
		}
	}
}

func TestUpgradePairingAndRetry(t *testing.T) {
	db, err := openStore(filepath.Join(t.TempDir(), "spool.db"))
	if err != nil {
		t.Fatal(err)
	}
	defer db.Close()
	old := device{Key: "physical-one|" + testID, Peer: "physical-one", Client: testID, Decision: "approved"}
	err = db.Update(func(tx *bolt.Tx) error {
		b, _ := json.Marshal(old)
		return tx.Bucket(deviceBucket).Put([]byte(old.Key), b)
	})
	if err != nil {
		t.Fatal(err)
	}
	a := newAdmissions(db, testFleet)
	a.updatePeers([]peer{{"physical-one", "192.168.5.1", "192.168.5.8"}})
	c := &mqtt.Client{ID: testClient, Net: mqtt.ClientConnection{Conn: localConn{}}}
	if a.connect(c) || a.allowed(c, topic) || a.decide(old.Key, "approved", testCode) == nil {
		t.Fatal("legacy approval bypass")
	}
	for i := 0; i < 5; i++ {
		if a.decide(testKey, "approved", "") == nil {
			t.Fatal("approval without code")
		}
	}
	if a.connect(c) || a.decide(testKey, "approved", testCode) == nil {
		t.Fatal("reconnect bypassed the cooldown")
	}
}
