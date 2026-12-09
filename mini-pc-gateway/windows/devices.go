package main

import (
	"bufio"
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"maps"
	"net"
	"net/netip"
	"regexp"
	"strings"
	"sync"
	"time"

	mqtt "github.com/mochi-mqtt/server/v2"
	bolt "go.etcd.io/bbolt"
)

var deviceBucket = []byte("field-device-approvals-v1")
var segment = regexp.MustCompile(`^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$`)

type peer struct {
	ID     string
	Local  string
	Remote string
}
type device struct {
	Key, Client, Peer, IP, Decision, Seen, Hardware string
	Online                                          bool
	Field                                           bool  `json:",omitempty"`
	Failed                                          int   `json:",omitempty"`
	RetryAfter                                      int64 `json:",omitempty"`
}
type controlCommand struct {
	Action, Key, Code string
	Peers             []peer
}
type routeStatus struct {
	Path  string
	State string
	At    time.Time
}
type snapshot struct {
	Routes                      map[string]routeStatus `json:",omitempty"`
	Devices                     []device
	Pending, Uploaded, Rejected uint64
}

// A current hotspot association and MQTT identity jointly identify a device. The operator's
// decision survives DHCP changes; each new socket is matched to both hotspot IP endpoints.
type admissions struct {
	routes      map[string]routeStatus
	credentials fieldCredentials
	mu          sync.RWMutex
	peers       map[[2]string]string
	sessions    map[*mqtt.Client]device
	db          *bolt.DB
}

func newAdmissions(db *bolt.DB, credentials fieldCredentials) *admissions {
	return &admissions{credentials: credentials, db: db, peers: make(map[[2]string]string), sessions: make(map[*mqtt.Client]device)}
}
func hostIP(addr string) string {
	if h, _, err := net.SplitHostPort(addr); err == nil {
		addr = h
	}
	ip, err := netip.ParseAddr(addr)
	if err != nil {
		return ""
	}
	return ip.WithZone("").Unmap().String()
}
func pairFor(c *mqtt.Client) [2]string {
	if c == nil || c.Net.Conn == nil {
		return [2]string{}
	}
	return [2]string{hostIP(c.Net.Conn.LocalAddr().String()), hostIP(c.Net.Conn.RemoteAddr().String())}
}
func (a *admissions) updatePeers(peers []peer) {
	m := make(map[[2]string]string)
	for _, p := range peers {
		l, r := hostIP(p.Local), hostIP(p.Remote)
		if p.ID != "" && l != "" && r != "" {
			m[[2]string{l, r}] = p.ID
		}
	}
	a.mu.Lock()
	a.peers = m
	a.mu.Unlock()
}
func (a *admissions) connect(c *mqtt.Client) bool {
	if c == nil {
		return false
	}
	hardware, id, valid := a.credentials.deviceFromClient(c.ID)
	if !valid {
		return false
	}
	pair := pairFor(c)
	a.mu.Lock()
	defer a.mu.Unlock()
	who := a.peers[pair]
	if who == "" {
		return false
	}
	key := who + "|" + hardware + "|" + id
	d := device{Key: key, Client: id, Hardware: hardware, Field: true, Peer: who, IP: pair[1], Decision: "pending", Seen: time.Now().UTC().Format(time.RFC3339)}
	err := a.db.Update(func(tx *bolt.Tx) error {
		b := tx.Bucket(deviceBucket)
		if old := b.Get([]byte(key)); old != nil {
			var previous device
			if err := json.Unmarshal(old, &previous); err != nil {
				return err
			}
			if previous.Field || previous.Decision == "blocked" {
				d.Decision = previous.Decision
				d.Failed, d.RetryAfter = previous.Failed, previous.RetryAfter
			}
		} else {
			// An old refusal for this Windows wireless peer survives the firmware's ID change.
			prefix := []byte(who + "|")
			cur := b.Cursor()
			for k, v := cur.Seek(prefix); k != nil && bytes.HasPrefix(k, prefix); k, v = cur.Next() {
				var old device
				if err := json.Unmarshal(v, &old); err != nil {
					return err
				}
				if !old.Field && old.Peer == who && old.Decision == "blocked" {
					d.Decision = "blocked"
					break
				}
			}
		}
		v, err := json.Marshal(d)
		if err != nil {
			return err
		}
		return b.Put([]byte(key), v)
	})
	// Persist discovery before refusing CONNECT. Pending nodes never start a telemetry session.
	if err != nil || d.Decision != "approved" {
		return false
	}
	a.sessions[c] = d
	return true
}
func (a *admissions) disconnect(c *mqtt.Client) { a.mu.Lock(); delete(a.sessions, c); a.mu.Unlock() }
func (a *admissions) decide(key, state, code string) error {
	if state != "approved" && state != "blocked" {
		return fmt.Errorf("无效审批")
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	var denial error
	err := a.db.Update(func(tx *bolt.Tx) error {
		b := tx.Bucket(deviceBucket)
		var d device
		if json.Unmarshal(b.Get([]byte(key)), &d) != nil {
			return fmt.Errorf("找不到设备")
		}
		if state == "approved" {
			if !d.Field {
				return fmt.Errorf("请使用现场固件重新连接设备")
			}
			now := time.Now().Unix()
			if now < d.RetryAfter {
				return fmt.Errorf("尝试过多，请在 %d 秒后重试", d.RetryAfter-now)
			}
			if !a.credentials.codeMatches(d.Hardware, code) {
				d.Failed++
				if d.Failed >= 5 {
					d.Failed = 0
					d.RetryAfter = now + 60
				}
				denial = fmt.Errorf("机器码不匹配，请核对所选设备和八位标签")
			} else {
				// Cloud deduplication uses the telemetry ID. Reject two boards sharing the same alias.
				err := b.ForEach(func(_, v []byte) error {
					var other device
					if err := json.Unmarshal(v, &other); err != nil {
						return err
					}
					if other.Field && other.Decision == "approved" && other.Hardware != d.Hardware && other.Client == d.Client {
						return fmt.Errorf("此遥测编号已绑定另一块板，请检查设备编号或撤销旧板授权")
					}
					return nil
				})
				if err != nil {
					return err
				}
				d.Failed, d.RetryAfter = 0, 0
			}
		}
		if denial == nil {
			d.Decision = state
		}
		data, _ := json.Marshal(d)
		return b.Put([]byte(key), data)
	})
	if denial != nil && err == nil {
		return denial
	}
	if err == nil {
		for c, d := range a.sessions {
			if d.Key == key {
				d.Decision = state
				a.sessions[c] = d
				if state == "blocked" && c.Net.Conn != nil {
					_ = c.Net.Conn.Close()
				}
			}
		}
	}
	return err
}
func deviceTopic(id, name string) bool {
	p := strings.Split(name, "/")
	if len(p) != 5 || p[0] != "zhifang" || p[1] != "v2" || !segment.MatchString(p[2]) || !segment.MatchString(p[3]) || p[4] != "telemetry" {
		return false
	}
	return id == p[3]
}

// Caller holds the read lock from this check through the durable queue transaction.
func (a *admissions) allowed(c *mqtt.Client, name string) bool {
	d, ok := a.sessions[c]
	return ok && d.Decision == "approved" && a.peers[pairFor(c)] == d.Peer && deviceTopic(d.Client, name)
}
func (a *admissions) recordRoute(operation, path, state string) {
	a.mu.Lock()
	defer a.mu.Unlock()
	if a.routes == nil {
		a.routes = make(map[string]routeStatus)
	}
	a.routes[operation] = routeStatus{path, state, time.Now().UTC()}
}

func (a *admissions) snapshot() (snapshot, error) {
	a.mu.RLock()
	defer a.mu.RUnlock()
	s := snapshot{Devices: []device{}, Routes: maps.Clone(a.routes)}
	on := map[string]bool{}
	for c, d := range a.sessions {
		if !c.Closed() && a.peers[pairFor(c)] == d.Peer {
			on[d.Key] = true
		}
	}
	err := a.db.View(func(tx *bolt.Tx) error {
		s.Uploaded = tx.Bucket(history).Sequence()
		s.Rejected = tx.Bucket(rejected).Sequence()
		s.Pending = tx.Bucket(pending).Sequence() - s.Uploaded - s.Rejected
		return tx.Bucket(deviceBucket).ForEach(func(_, v []byte) error {
			var d device
			if err := json.Unmarshal(v, &d); err != nil {
				return err
			}
			if !d.Field && d.Decision == "approved" {
				d.Decision = "pending"
			}
			d.Online = on[d.Key]
			s.Devices = append(s.Devices, d)
			return nil
		})
	})
	return s, err
}

type controls struct {
	input  io.Reader
	output io.Writer
}

func (c controls) serve(ctx context.Context, cancel context.CancelFunc, a *admissions) {
	events := make(chan controlCommand)
	go func() {
		defer close(events)
		scanner := bufio.NewScanner(c.input)
		for scanner.Scan() {
			var e controlCommand
			if json.Unmarshal(scanner.Bytes(), &e) == nil {
				select {
				case events <- e:
				case <-ctx.Done():
					return
				}
			}
		}
	}()
	ticker := time.NewTicker(time.Second)
	defer ticker.Stop()
	emit := func() {
		s, err := a.snapshot()
		if err == nil {
			b, _ := json.Marshal(s)
			fmt.Fprintln(c.output, "@field "+string(b))
		}
	}
	emit()
	for {
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
			emit()
		case e, ok := <-events:
			if !ok || e.Action == "stop" {
				cancel()
				return
			}
			switch e.Action {
			case "peers":
				a.updatePeers(e.Peers)
			case "approved", "blocked":
				if err := a.decide(e.Key, e.Action, e.Code); err != nil {
					fmt.Fprintln(c.output, "@error "+err.Error())
				}
			}
			emit()
		}
	}
}
