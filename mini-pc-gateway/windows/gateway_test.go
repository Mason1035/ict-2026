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
	a := newAdmissions(db)
	g.admissions = a
	c := &mqtt.Client{ID: "NODE-01-REAL-TEST", Net: mqtt.ClientConnection{Conn: localConn{}}}
	a.updatePeers([]peer{{"physical-one", "192.168.5.1", "192.168.5.8"}})
	if !a.connect(c) {
		t.Fatal("hotspot binding")
	}
	packet := packets.Packet{TopicName: topic, Payload: probePayload}
	if _, err = g.OnPublish(c, packet); err == nil {
		t.Fatal("pending device allowed")
	}
	if err = a.decide("physical-one|NODE-01-REAL-TEST", "approved"); err != nil {
		t.Fatal(err)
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
