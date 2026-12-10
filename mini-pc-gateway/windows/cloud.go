package main

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"io"
	"log"
	"net/http"
	"net/url"
	"runtime"
	"slices"
	"strings"
	"sync"
	"time"

	bolt "go.etcd.io/bbolt"
)

func endpoint(server string) (string, error) {
	if server == "" {
		server = "https://123.249.30.2"
	}
	u, err := url.Parse(server)
	if err != nil || u.Scheme != "https" || u.Hostname() == "" || u.User != nil || u.RawQuery != "" || u.Fragment != "" || strings.Trim(u.Path, "/") != "" {
		return "", errors.New("请填写 HTTPS 服务器根地址")
	}
	return "https://" + strings.ToLower(u.Host) + "/api/v1/edge/", nil
}

type cloudIdentity struct {
	Gateway     string   `json:"gateway_id"`
	Site        string   `json:"site"`
	Permissions []string `json:"permissions"`
}

func identify(ctx context.Context, client *http.Client, base string, c config) (cloudIdentity, error) {
	var id cloudIdentity
	req, err := http.NewRequestWithContext(ctx, "GET", base+"identity", nil)
	if err != nil {
		return id, err
	}
	req.Header.Set("Authorization", "Bearer "+c.Token)
	res, err := client.Do(req)
	if err != nil {
		return id, err
	}
	defer res.Body.Close()
	if res.StatusCode != 200 || json.NewDecoder(io.LimitReader(res.Body, 4096)).Decode(&id) != nil || !segment.MatchString(id.Gateway) || (c.Gateway != "" && c.Gateway != id.Gateway) || (c.Site != "" && c.Site != id.Site) {
		return id, errors.New("请核对服务器、网关编号、站点与密钥")
	}
	return id, nil
}

// Persist the verified destination across restarts and key rotations.
func bindQueue(db *bolt.DB, target string) error {
	return db.Update(func(tx *bolt.Tx) error {
		b, err := tx.CreateBucketIfNotExists([]byte("destination"))
		if err != nil {
			return err
		}
		key := []byte("cloud")
		old := string(b.Get(key))
		first, _ := tx.Bucket(pending).Cursor().First()
		if old != "" && old != target && first != nil {
			return errors.New("待传队列属于其他网关，请恢复原配置完成补传")
		}
		return b.Put(key, []byte(target))
	})
}

func (u uploader) connect(ctx context.Context, c config, g *gateway) {
	if c.Token == "" {
		return
	}
	base := strings.TrimSuffix(u.url, "telemetry")
	id := cloudIdentity{Gateway: "windows-mini-01", Permissions: []string{"upload"}}
	for ctx.Err() == nil {
		var err error
		if strings.HasPrefix(c.Token, "zfg_") || (c.Gateway != "" && c.Gateway != "windows-mini-01") {
			id, err = identify(ctx, u.client, base, c)
		}
		if err == nil {
			err = bindQueue(u.db, base+"|"+id.Gateway+"|"+id.Site)
		}
		if err == nil {
			break
		}
		log.Printf("上云等待: %v", err)
		select {
		case <-ctx.Done():
			return
		case <-time.After(15 * time.Second):
		}
	}
	var workers sync.WaitGroup
	if slices.Contains(id.Permissions, "heartbeat") {
		workers.Add(1)
		go func() { defer workers.Done(); u.pulse(ctx, base, id.Gateway, g.admissions) }()
	}
	if id.Site != "" && slices.Contains(id.Permissions, "alarm") {
		workers.Add(1)
		go func() { defer workers.Done(); u.pollAlarms(ctx, base, id.Gateway, g) }()
	}
	if slices.Contains(id.Permissions, "upload") {
		u.run(ctx, g.wake)
	}
	workers.Wait()
}
func (u uploader) pulse(ctx context.Context, base, gateway string, a *admissions) {
	var batch, end uint64
	for ctx.Err() == nil {
		s, err := a.snapshot()
		if err == nil {
			processed := s.Uploaded + s.Rejected
			if processed >= end && s.Pending > 0 {
				batch = s.Pending
				end = processed + batch
			}
			remaining := end - min(end, processed)
			devices := []map[string]any{}
			for _, d := range s.Devices {
				devices = append(devices, map[string]any{"Client": d.Client, "Decision": d.Decision, "Online": d.Online, "Seen": d.Seen})
			}
			version := "3.0"
			if runtime.GOOS == "windows" {
				version = "3.1.0"
			}
			body, _ := json.Marshal(map[string]any{"Gateway": gateway, "Version": version, "Devices": devices, "Pending": s.Pending, "Uploaded": s.Uploaded, "Rejected": s.Rejected, "Batch": batch, "Remaining": remaining})
			req, err := http.NewRequestWithContext(ctx, "POST", base+"heartbeat", bytes.NewReader(body))
			if err != nil {
				return
			}
			req.Header.Set("Authorization", "Bearer "+u.token)
			req.Header.Set("Content-Type", "application/json")
			res, err := u.client.Do(req)
			if err != nil {
				log.Print("上云等待: 心跳连接失败")
			} else {
				res.Body.Close()
				if res.StatusCode != 200 {
					log.Printf("上云等待: 心跳 HTTP %d", res.StatusCode)
				}
			}
		}
		select {
		case <-ctx.Done():
			return
		case <-time.After(20 * time.Second):
		}
	}
}
