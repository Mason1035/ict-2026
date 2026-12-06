package main

import (
	"bytes"
	_ "embed"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"time"
)

//go:embed software-probe.json
var probePayload json.RawMessage

func checkCloud(client *http.Client, token string) error {
	return probeAt(client, token, cloudURL)
}
func probeAt(client *http.Client, token, endpoint string) error {
	body, err := json.Marshal(envelope{topic, time.Now().UTC().Format(time.RFC3339Nano), probePayload})
	if err != nil {
		return err
	}
	req, err := http.NewRequest("POST", endpoint+"?probe=true", bytes.NewReader(body))
	if err != nil {
		return err
	}
	req.Header.Set("Authorization", "Bearer "+token)
	req.Header.Set("Content-Type", "application/json")
	resp, err := client.Do(req)
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	var receipt struct {
		Durable       bool
		Store, Status string
	}
	if resp.StatusCode != 200 {
		return fmt.Errorf("云端返回 HTTP %d", resp.StatusCode)
	}
	if err := json.NewDecoder(io.LimitReader(resp.Body, 8192)).Decode(&receipt); err != nil {
		return err
	}
	if !receipt.Durable || receipt.Store != "software_probe" || (receipt.Status != "accepted" && receipt.Status != "duplicate") {
		return fmt.Errorf("未收到自检库持久化回执")
	}
	fmt.Println("云端 HTTPS、鉴权和自检库写入成功。真机样本请在网关启动后观察。")
	return nil
}

func cloudStatus(client *http.Client, token, base string) error {
	req, err := http.NewRequest("GET", base+"status", nil)
	if err != nil {
		return err
	}
	req.Header.Set("Authorization", "Bearer "+token)
	resp, err := client.Do(req)
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode != 200 {
		return fmt.Errorf("查询云端状态失败 HTTP %d", resp.StatusCode)
	}
	var result struct {
		Count int64 `json:"count"`
		Last  *struct {
			Cloud   string   `json:"cloud_received_at"`
			Edge    string   `json:"edge_received_at"`
			Payload identity `json:"payload"`
		} `json:"last_uploaded"`
	}
	if err = json.NewDecoder(io.LimitReader(resp.Body, 65536)).Decode(&result); err != nil {
		return err
	}
	fmt.Printf("云端设备库累计 %d 条。\n", result.Count)
	if s := result.Last; s != nil && s.Payload.Boot != nil && s.Payload.Seq != nil {
		fmt.Printf("最近上传 %s boot=%d seq=%d\n小主机接收 %s\n云端写入 %s\n", s.Payload.Device, *s.Payload.Boot, *s.Payload.Seq, s.Edge, s.Cloud)
	}
	return nil
}
