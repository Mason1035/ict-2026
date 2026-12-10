package main

import (
	"bytes"
	"context"
	"encoding/json"
	"io"
	"net/http"
	"regexp"
	"time"

	mqtt "github.com/mochi-mqtt/server/v2"
	"github.com/mochi-mqtt/server/v2/packets"
)

const fieldAlarmPrefix = "zhifang/field-alarm/"
const alarmObservationAge = 4 * time.Second

var alarmEpisode = regexp.MustCompile(`^[0-9a-f]{32}$`)

type fieldAlarm struct {
	Device   string `json:"device"`
	State    string `json:"state"`
	Episode  string `json:"episode"`
	observed time.Time
}

type muteCommand struct {
	Device  string `json:"device"`
	Episode string `json:"episode"`
	TTL     int    `json:"ttl_ms"`
}

func (a fieldAlarm) key() string { return a.Device + "/" + a.Episode }

func fieldAlarmTopic(device, leaf string) string {
	return fieldAlarmPrefix + device + "/" + leaf
}

func parseFieldAlarm(payload []byte) (state, episode string, ok bool) {
	if bytes.Equal(payload, []byte("I")) {
		return "I", "", true
	}
	if len(payload) != 34 || payload[1] != ' ' || (payload[0] != 'A' && payload[0] != 'M') ||
		!alarmEpisode.Match(payload[2:]) {
		return "", "", false
	}
	return string(payload[0]), string(payload[2:]), true
}

// Caller holds the admissions lock. The cloud channel follows the same
// current hotspot association and local approval as telemetry.
func (g *gateway) fieldAlarmPeer(c *mqtt.Client) (device, bool) {
	d, ok := g.admissions.sessions[c]
	return d, ok && d.Decision == "approved" && !c.Closed() && g.admissions.peers[pairFor(c)] == d.Peer
}

func (g *gateway) receiveAlarm(c *mqtt.Client, p packets.Packet) (packets.Packet, error) {
	state, episode, valid := parseFieldAlarm(p.Payload)
	g.admissions.mu.Lock()
	defer g.admissions.mu.Unlock()
	d, live := g.fieldAlarmPeer(c)
	if !live || !valid || p.FixedHeader.Retain || p.TopicName != fieldAlarmTopic(d.Client, "state") {
		return p, packets.ErrRejectPacket
	}
	alarm := fieldAlarm{Device: d.Client, State: state, Episode: episode, observed: time.Now()}
	if episode != "" && g.alarms[c].Episode != episode && len(g.alarmEvents) < 64 {
		g.alarmEvents[alarm.key()] = alarm
	}
	g.alarms[c] = alarm
	return p, nil
}

func (g *gateway) fieldAlarms() ([]fieldAlarm, []fieldAlarm) {
	g.admissions.mu.RLock()
	defer g.admissions.mu.RUnlock()
	alarms := []fieldAlarm{}
	for client, alarm := range g.alarms {
		if _, live := g.fieldAlarmPeer(client); live && time.Since(alarm.observed) < alarmObservationAge {
			alarms = append(alarms, alarm)
		}
	}
	events := make([]fieldAlarm, 0, len(g.alarmEvents))
	for _, event := range g.alarmEvents {
		events = append(events, event)
	}
	return alarms, events
}

func (g *gateway) deliverMute(command muteCommand, started time.Time) {
	if !segment.MatchString(command.Device) || !alarmEpisode.MatchString(command.Episode) ||
		command.TTL <= 0 || command.TTL > 8000 || time.Since(started) >= time.Duration(command.TTL)*time.Millisecond {
		return
	}
	g.admissions.mu.RLock()
	matched := false
	for client, alarm := range g.alarms {
		if _, live := g.fieldAlarmPeer(client); live && alarm.Device == command.Device &&
			alarm.State == "A" && alarm.Episode == command.Episode && time.Since(alarm.observed) < alarmObservationAge {
			matched = true
			break
		}
	}
	g.admissions.mu.RUnlock()
	if matched {
		// QoS 0, no retain or offline queue. The board validates the current
		// episode again and reports mute only after its output is off.
		_ = g.broker.Publish(fieldAlarmTopic(command.Device, "mute"), []byte("MUTE "+command.Episode), false, 0)
	}
}

func (u uploader) pollAlarms(ctx context.Context, base, gateway string, g *gateway) {
	ticker := time.NewTicker(2 * time.Second)
	defer ticker.Stop()
	for ctx.Err() == nil {
		u.syncAlarms(ctx, base, gateway, g)
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
		}
	}
}

func (u uploader) syncAlarms(ctx context.Context, base, gateway string, g *gateway) {
	alarms, events := g.fieldAlarms()
	body, err := json.Marshal(map[string]any{"gateway": gateway, "alarms": alarms, "events": events})
	if err != nil {
		return
	}
	started := time.Now()
	ctx, cancel := context.WithTimeout(ctx, 4*time.Second)
	defer cancel()
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, base+"field-alarms/sync", bytes.NewReader(body))
	if err != nil {
		return
	}
	req.Header.Set("Authorization", "Bearer "+u.token)
	req.Header.Set("Content-Type", "application/json")
	res, err := u.client.Do(req)
	if err != nil {
		return
	}
	defer res.Body.Close()
	var result struct {
		Commands []muteCommand `json:"commands"`
	}
	if res.StatusCode != http.StatusOK || json.NewDecoder(io.LimitReader(res.Body, 4096)).Decode(&result) != nil ||
		len(result.Commands) > 8 {
		return
	}
	g.admissions.mu.Lock()
	for _, event := range events {
		delete(g.alarmEvents, event.key())
	}
	g.admissions.mu.Unlock()
	for _, command := range result.Commands {
		g.deliverMute(command, started)
	}
}
