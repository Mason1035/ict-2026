package main

import (
	"bytes"
	"context"
	"crypto/subtle"
	"encoding/binary"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"os"
	"os/signal"
	"path/filepath"
	"runtime"
	"strings"
	"sync"
	"time"
	"unicode/utf8"

	mqtt "github.com/mochi-mqtt/server/v2"
	"github.com/mochi-mqtt/server/v2/listeners"
	"github.com/mochi-mqtt/server/v2/packets"
	bolt "go.etcd.io/bbolt"
	"golang.org/x/term"
)

const topic = "zhifang/v2/NODE01-STAGE23-TEST/NODE-01-REAL-TEST/telemetry"
const cloudURL = "https://123.249.30.2/api/v1/edge/telemetry"
const maxPayload = 16 * 1024

var pending, history, rejected = []byte("pending"), []byte("uploaded"), []byte("rejected")

type config struct{ Token, Server, Gateway, Site string }
type envelope struct {
	Topic    string          `json:"topic"`
	Received string          `json:"edge_received_at"`
	Payload  json.RawMessage `json:"payload"`
}
type identity struct {
	Site   string `json:"site_id"`
	Device string `json:"device_id"`
	Boot   *int64 `json:"boot_id"`
	Seq    *int64 `json:"seq"`
}

func sameInt(a, b *int64) bool { return a != nil && b != nil && *a == *b }

func readSecret(label string) (string, error) {
	fmt.Print(label)
	b, err := term.ReadPassword(int(os.Stdin.Fd()))
	fmt.Println()
	return string(b), err
}
func configure(path string) error {
	token, err := readSecret("云端接入密钥（隐藏输入）: ")
	if err != nil {
		return err
	}
	token = strings.TrimSpace(token)
	if len(token) < 32 || strings.ContainsAny(token, " \r\n\t") {
		return errors.New("云端密钥无效")
	}
	data, _ := json.Marshal(config{Token: token})
	sealed, err := protect(data)
	if err != nil {
		return err
	}
	f, err := os.CreateTemp(filepath.Dir(path), ".setup-*")
	if err != nil {
		return err
	}
	defer os.Remove(f.Name())
	_, err = f.Write(sealed)
	closeErr := f.Close()
	if err != nil {
		return err
	}
	if closeErr != nil {
		return closeErr
	}
	return os.Rename(f.Name(), path)
}

type gateway struct {
	mqtt.HookBase
	cfg         config
	db          *bolt.DB
	wake        chan struct{}
	admissions  *admissions
	broker      *mqtt.Server
	alarms      map[*mqtt.Client]fieldAlarm
	alarmEvents map[string]fieldAlarm
}

func (g *gateway) ID() string { return "node01-intake" }
func (g *gateway) Provides(k byte) bool {
	return k == mqtt.OnConnectAuthenticate || k == mqtt.OnACLCheck || k == mqtt.OnPublish || k == mqtt.OnDisconnect
}
func (g *gateway) OnConnectAuthenticate(c *mqtt.Client, p packets.Packet) bool {
	u := subtle.ConstantTimeCompare(p.Connect.Username, []byte(g.admissions.credentials.user))
	s := subtle.ConstantTimeCompare(p.Connect.Password, []byte(g.admissions.credentials.password))
	return u&s == 1 && !p.Connect.WillFlag && g.admissions.connect(c)
}
func (g *gateway) OnDisconnect(c *mqtt.Client, _ error, _ bool) {
	g.admissions.disconnect(c)
	g.admissions.mu.Lock()
	delete(g.alarms, c)
	g.admissions.mu.Unlock()
}
func (g *gateway) OnACLCheck(c *mqtt.Client, name string, write bool) bool {
	g.admissions.mu.RLock()
	defer g.admissions.mu.RUnlock()
	if strings.HasPrefix(name, fieldAlarmPrefix) {
		d, live := g.fieldAlarmPeer(c)
		return live && ((write && name == fieldAlarmTopic(d.Client, "state")) ||
			(!write && name == fieldAlarmTopic(d.Client, "mute")))
	}
	return write && g.admissions.allowed(c, name)
}
func (g *gateway) OnPublish(c *mqtt.Client, p packets.Packet) (packets.Packet, error) {
	if strings.HasPrefix(p.TopicName, fieldAlarmPrefix) {
		if c.Net.Inline && !p.FixedHeader.Retain {
			return p, nil
		}
		return g.receiveAlarm(c, p)
	}
	g.admissions.mu.RLock()
	defer g.admissions.mu.RUnlock()
	if !g.admissions.allowed(c, p.TopicName) || p.FixedHeader.Retain {
		return p, packets.ErrRejectPacket
	}
	bucket := pending
	var data []byte
	var err error
	if len(p.Payload) > maxPayload || !utf8.Valid(p.Payload) || !json.Valid(p.Payload) {
		bucket = rejected
		data, _ = json.Marshal(map[string]any{"at": time.Now().UTC(), "error": "invalid JSON or oversize MQTT payload", "raw_base64": p.Payload})
	} else {
		if g.cfg.Site != "" && strings.Split(p.TopicName, "/")[2] != g.cfg.Site {
			bucket = rejected
			log.Print("站点不匹配，已隔离")
		}
		data, err = json.Marshal(envelope{p.TopicName, time.Now().UTC().Format(time.RFC3339Nano), p.Payload})
		if err != nil {
			return p, packets.ErrRejectPacket
		}
	}
	err = g.db.Update(func(tx *bolt.Tx) error {
		seq, err := tx.Bucket(pending).NextSequence()
		if err != nil {
			return err
		}
		var key [8]byte
		binary.BigEndian.PutUint64(key[:], seq)
		if bytes.Equal(bucket, rejected) {
			if _, err := tx.Bucket(rejected).NextSequence(); err != nil {
				return err
			}
		}
		return tx.Bucket(bucket).Put(key[:], data)
	})
	if err != nil {
		log.Printf("本地写盘失败: %v", err)
		return p, packets.ErrRejectPacket
	}
	select {
	case g.wake <- struct{}{}:
	default:
	}
	return p, nil
}
func openStore(path string) (*bolt.DB, error) {
	db, err := bolt.Open(path, 0600, &bolt.Options{Timeout: time.Second})
	if err != nil {
		return nil, err
	}
	err = db.Update(func(tx *bolt.Tx) error {
		for _, name := range [][]byte{pending, history, rejected, deviceBucket} {
			if _, err := tx.CreateBucketIfNotExists(name); err != nil {
				return err
			}
		}
		return nil
	})
	if err != nil {
		db.Close()
		return nil, err
	}
	return db, nil
}

type uploader struct {
	client     *http.Client
	url, token string
	db         *bolt.DB
}

func (u uploader) next(ctx context.Context) (bool, error) {
	var key, data []byte
	err := u.db.View(func(tx *bolt.Tx) error {
		k, v := tx.Bucket(pending).Cursor().First()
		key = bytes.Clone(k)
		data = bytes.Clone(v)
		return nil
	})
	if err != nil || key == nil {
		return false, err
	}
	req, err := http.NewRequestWithContext(ctx, "POST", u.url, bytes.NewReader(data))
	if err != nil {
		return false, err
	}
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("Authorization", "Bearer "+u.token)
	resp, err := u.client.Do(req)
	if err != nil {
		return false, err
	}
	defer resp.Body.Close()
	body, err := io.ReadAll(io.LimitReader(resp.Body, 8192))
	if err != nil {
		return false, err
	}
	dest := history
	item := data
	switch resp.StatusCode {
	case 200:
		var receipt struct {
			Durable     bool     `json:"durable"`
			Status      string   `json:"status"`
			ID          identity `json:"identity"`
			TelemetryID string   `json:"telemetry_id"`
			Store       string   `json:"store"`
		}
		var sent struct {
			Payload identity `json:"payload"`
		}
		if json.Unmarshal(body, &receipt) != nil || json.Unmarshal(data, &sent) != nil || !receipt.Durable || receipt.Store != "device" || receipt.TelemetryID == "" || (receipt.Status != "accepted" && receipt.Status != "duplicate") || receipt.ID.Site != sent.Payload.Site || receipt.ID.Device != sent.Payload.Device || !sameInt(receipt.ID.Boot, sent.Payload.Boot) || !sameInt(receipt.ID.Seq, sent.Payload.Seq) {
			return false, errors.New("云端回执与本包不匹配，将重试")
		}
	case 409, 413, 422:
		dest = rejected
		item, _ = json.Marshal(map[string]any{"http": resp.StatusCode, "reason": string(body), "record": json.RawMessage(data)})
		log.Printf("本包已隔离 HTTP %d，继续接收后续数据", resp.StatusCode)
	default:
		return false, fmt.Errorf("云端返回 HTTP %d，数据保留在本地", resp.StatusCode)
	}
	err = u.db.Update(func(tx *bolt.Tx) error {
		if _, err := tx.Bucket(dest).NextSequence(); err != nil {
			return err
		}
		if err := tx.Bucket(dest).Put(key, item); err != nil {
			return err
		}
		return tx.Bucket(pending).Delete(key)
	})
	return err == nil, err
}
func (u uploader) run(ctx context.Context, wake <-chan struct{}) {
	delay := time.Second
	for ctx.Err() == nil {
		if u.token == "" {
			return
		}
		worked, err := u.next(ctx)
		if err != nil {
			if ctx.Err() != nil {
				return
			}
			log.Printf("上云等待: %v", err)
			select {
			case <-ctx.Done():
				return
			case <-time.After(delay):
			}
			delay = min(60*time.Second, delay*2)
			continue
		}
		delay = time.Second
		if !worked {
			select {
			case <-ctx.Done():
				return
			case <-wake:
			case <-time.After(3 * time.Second):
			}
		}
	}
}
func report(db *bolt.DB) {
	err := db.View(func(tx *bolt.Tx) error {
		p, h, r := tx.Bucket(pending), tx.Bucket(history), tx.Bucket(rejected)
		fmt.Printf("待传 %d | 已确认 %d | 隔离 %d", p.Sequence()-h.Sequence()-r.Sequence(), h.Sequence(), r.Sequence())
		pk, pv := p.Cursor().Last()
		hk, hv := h.Cursor().Last()
		latest := hv
		if bytes.Compare(pk, hk) > 0 {
			latest = pv
		}
		var sample struct {
			Received string `json:"edge_received_at"`
			Payload  struct {
				identity
				Soil struct {
					Top    *int `json:"top_raw"`
					Middle *int `json:"middle_raw"`
					Toe    *int `json:"toe_raw"`
				} `json:"soil"`
			} `json:"payload"`
		}
		if json.Unmarshal(latest, &sample) == nil && sample.Payload.Boot != nil && sample.Payload.Seq != nil {
			fmt.Printf(" | 接收 %s boot=%d seq=%d 土壤原始值=%s/%s/%s", sample.Received, *sample.Payload.Boot, *sample.Payload.Seq, raw(sample.Payload.Soil.Top), raw(sample.Payload.Soil.Middle), raw(sample.Payload.Soil.Toe))
		}
		fmt.Println()
		return nil
	})
	if err != nil {
		log.Print(err)
	}
}
func raw(v *int) string {
	if v == nil {
		return "--"
	}
	return fmt.Sprint(*v)
}
func start(ctx context.Context, c config, dataDir, addr, url string, client *http.Client, control controls, credentials fieldCredentials) error {
	if !credentials.ready() {
		return errors.New("接收器缺少固定现场配置，请安装与固件匹配的构建")
	}
	ctx, cancel := context.WithCancel(ctx)
	defer cancel()
	db, err := openStore(filepath.Join(dataDir, "telemetry.db"))
	if err != nil {
		return err
	}
	defer db.Close()
	if c.Gateway != "" && c.Site != "" {
		if !segment.MatchString(c.Gateway) || !segment.MatchString(c.Site) {
			return errors.New("网关或站点编号无效")
		}
		if err := bindQueue(db, strings.TrimSuffix(url, "telemetry")+"|"+c.Gateway+"|"+c.Site); err != nil {
			return err
		}
	}
	g := &gateway{cfg: c, db: db, wake: make(chan struct{}, 1), admissions: newAdmissions(db, credentials)}
	if runtime.GOOS == "windows" && strings.HasPrefix(url, "https://") {
		client = fieldHTTP(url, client, g.admissions.recordRoute)
	}
	caps := mqtt.NewDefaultServerCapabilities()
	caps.MaximumPacketSize = 24 * 1024
	caps.MaximumClients = 8
	caps.RetainAvailable = 0
	caps.MaximumQos = 1
	srv := mqtt.New(&mqtt.Options{Capabilities: caps, InlineClient: true})
	g.broker = srv
	g.alarms = make(map[*mqtt.Client]fieldAlarm)
	g.alarmEvents = make(map[string]fieldAlarm)
	if err = srv.AddHook(g, nil); err != nil {
		return err
	}
	if err = srv.AddListener(listeners.NewTCP(listeners.Config{ID: "esp32", Address: addr})); err != nil {
		return err
	}
	if err = srv.Serve(); err != nil {
		return err
	}
	defer srv.Close()
	log.Printf("MQTT 已监听 %s，等待 ESP32；本地记录目录 %s", addr, dataDir)
	ifaces, _ := net.InterfaceAddrs()
	for _, iface := range ifaces {
		if n, ok := iface.(*net.IPNet); ok && n.IP.To4() != nil && n.IP.IsPrivate() {
			fmt.Printf("可核对局域网地址 mqtt://%s:1883\n", n.IP)
		}
	}
	ticker := time.NewTicker(15 * time.Second)
	defer ticker.Stop()
	var wg sync.WaitGroup
	wg.Add(2)
	go func() { defer wg.Done(); control.serve(ctx, cancel, g.admissions) }()
	go func() { defer wg.Done(); uploader{client, url, c.Token, db}.connect(ctx, c, g) }()
	report(db)
	for {
		select {
		case <-ctx.Done():
			wg.Wait()
			return nil
		case <-ticker.C:
			report(db)
		}
	}
}
func run() error {
	if runtime.GOOS == "darwin" && len(os.Args) == 2 && (os.Args[1] == "mac-field" || os.Args[1] == "mac-identify") {
		return macDesktop(os.Args[1])
	}
	base, err := os.UserConfigDir()
	if err != nil {
		return err
	}
	if local := os.Getenv("LOCALAPPDATA"); local != "" {
		base = local
	}
	dir := filepath.Join(base, "ZhishaoEdge")
	if err = os.MkdirAll(dir, 0700); err != nil {
		return err
	}
	file := filepath.Join(dir, "gateway.config")
	_, err = os.Stat(file)
	if os.IsNotExist(err) || (len(os.Args) > 1 && os.Args[1] == "setup") {
		if err = configure(file); err != nil {
			return err
		}
	}
	b, err := os.ReadFile(file)
	if err != nil {
		return err
	}
	b, err = unprotect(b)
	if err != nil {
		return fmt.Errorf("无法用当前 Windows 账户解密配置: %w", err)
	}
	var cfg config
	if err = json.Unmarshal(b, &cfg); err != nil {
		return err
	}
	baseURL, err := endpoint(cfg.Server)
	if err != nil {
		return err
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt)
	defer stop()
	client := &http.Client{Timeout: 12 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	if len(os.Args) > 1 && os.Args[1] == "status" {
		return cloudStatus(client, cfg.Token, baseURL)
	}
	if len(os.Args) > 1 && os.Args[1] == "check" {
		return probeAt(client, cfg.Token, baseURL+"telemetry")
	}
	if len(os.Args) < 2 || os.Args[1] != "field" {
		return errors.New("请从智哨现场网关桌面程序启动热点和设备管理")
	}
	return start(ctx, cfg, dir, "0.0.0.0:1883", baseURL+"telemetry", client, controls{os.Stdin, os.Stdout}, fleet)
}
func main() {
	if err := run(); err != nil {
		log.Printf("启动失败: %v", err)
		os.Exit(1)
	}
}
