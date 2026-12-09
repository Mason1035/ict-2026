// Package satellite defines the project's authenticated test-summary format.
// Its wire format is independent of a satellite provider and terminal.
package satellite

import (
	"context"
	"crypto/hmac"
	"crypto/sha256"
	"encoding/binary"
	"errors"
	"fmt"
	"regexp"
)

const (
	version    = 1
	fixedSize  = 24 // version, type, lengths, boot, seq, relative tilt, voltage
	tagSize    = 16
	testHealth = 1
)

var segment = regexp.MustCompile(`^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$`)

// Summary references one original sample. The signed tilt is in millidegrees
// and voltage in millivolts. Both readings are required in this frame type.
type Summary struct {
	Site, Device string
	Boot, Seq    uint64
	TiltMilliDeg int16
	BatteryMV    uint16
}

// Codec is scoped to one key and transport budget. Provision an independent
// 32-byte key for each gateway and environment; never reuse MQTT or API tokens.
type Codec struct {
	key   [32]byte
	limit int
}

func NewCodec(key []byte, maxFrame int) (*Codec, error) {
	if len(key) != 32 || maxFrame < fixedSize+2+tagSize {
		return nil, errors.New("invalid key length or frame budget")
	}
	c := &Codec{limit: maxFrame}
	copy(c.key[:], key)
	return c, nil
}
func (c *Codec) tag(data []byte) []byte {
	mac := hmac.New(sha256.New, c.key[:])
	mac.Write([]byte("GEO-SENTRY/test-summary/v1\x00"))
	mac.Write(data)
	return mac.Sum(nil)[:tagSize]
}
func (c *Codec) Encode(s Summary) ([]byte, error) {
	if !segment.MatchString(s.Site) || !segment.MatchString(s.Device) {
		return nil, errors.New("invalid site or device")
	}
	n := fixedSize + len(s.Site) + len(s.Device)
	if n+tagSize > c.limit {
		return nil, fmt.Errorf("summary exceeds %d byte budget", c.limit)
	}
	b := make([]byte, n, n+tagSize)
	b[0] = version
	b[1] = testHealth
	b[2] = byte(len(s.Site))
	b[3] = byte(len(s.Device))
	binary.BigEndian.PutUint64(b[4:12], s.Boot)
	binary.BigEndian.PutUint64(b[12:20], s.Seq)
	binary.BigEndian.PutUint16(b[20:22], uint16(s.TiltMilliDeg))
	binary.BigEndian.PutUint16(b[22:24], s.BatteryMV)
	copy(b[fixedSize:], s.Site)
	copy(b[fixedSize+len(s.Site):], s.Device)
	return append(b, c.tag(b)...), nil
}
func (c *Codec) Decode(b []byte) (Summary, error) {
	if len(b) < fixedSize+tagSize || len(b) > c.limit || b[0] != version || b[1] != testHealth {
		return Summary{}, errors.New("unsupported or invalid frame")
	}
	split := fixedSize + int(b[2])
	end := split + int(b[3])
	if end+tagSize != len(b) || !hmac.Equal(c.tag(b[:end]), b[end:]) {
		return Summary{}, errors.New("frame length or authentication failed")
	}
	site, device := string(b[fixedSize:split]), string(b[split:end])
	if !segment.MatchString(site) || !segment.MatchString(device) {
		return Summary{}, errors.New("invalid site or device")
	}
	return Summary{Site: site, Device: device, Boot: binary.BigEndian.Uint64(b[4:12]), Seq: binary.BigEndian.Uint64(b[12:20]), TiltMilliDeg: int16(binary.BigEndian.Uint16(b[20:22])), BatteryMV: binary.BigEndian.Uint16(b[22:24])}, nil
}

// Terminal.Submit returns nil once the terminal accepts the frame. This local
// result never acknowledges cloud persistence and must not dequeue telemetry.
type Terminal interface {
	Submit(ctx context.Context, frame []byte) error
}

func (c *Codec) Submit(ctx context.Context, t Terminal, s Summary) error {
	if err := ctx.Err(); err != nil {
		return err
	}
	if t == nil {
		return errors.New("missing satellite terminal")
	}
	b, err := c.Encode(s)
	if err != nil {
		return err
	}
	return t.Submit(ctx, b)
}
