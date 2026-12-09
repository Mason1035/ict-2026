package satellite

import (
	"bytes"
	"context"
	"crypto/rand"
	"errors"
	"fmt"
	"testing"
)

func ExampleCodec_Submit() {
	key := make([]byte, 32)
	if _, err := rand.Read(key); err != nil {
		panic(err)
	}
	codec, _ := NewCodec(key, 96)
	terminal, _ := NewLoopbackTerminal(1)
	ctx := context.Background()
	sample := Summary{Site: "test-site", Device: "test-node", Boot: 2, Seq: 71, TiltMilliDeg: -125, BatteryMV: 3300}
	if err := codec.Submit(ctx, terminal, sample); err != nil {
		panic(err)
	}
	frame, _ := terminal.Receive(ctx)
	decoded, err := codec.Decode(frame)
	fmt.Println(decoded.Site, decoded.Device, decoded.Seq, err)
	// Output: test-site test-node 71 <nil>
}

func TestFrameBoundaries(t *testing.T) {
	key := bytes.Repeat([]byte{1}, 32)
	s := Summary{Site: "A", Device: "B", Boot: 1 << 60, Seq: 27, TiltMilliDeg: -1234, BatteryMV: 3456}
	codec, err := NewCodec(key, 42)
	if err != nil {
		t.Fatal(err)
	}
	b, err := codec.Encode(s)
	if err != nil || len(b) != 42 {
		t.Fatal("unexpected wire length", err)
	}
	got, err := codec.Decode(b)
	if err != nil || got != s {
		t.Fatal("round trip", got, err)
	}
	for i := range b {
		b[i] ^= 1
		if _, err := codec.Decode(b); err == nil {
			t.Fatalf("accepted change at %d", i)
		}
		b[i] ^= 1
	}
	for i := 0; i < len(b); i++ {
		if _, err := codec.Decode(b[:i]); err == nil {
			t.Fatal("accepted truncation")
		}
	}
	wrong, _ := NewCodec(bytes.Repeat([]byte{2}, 32), 42)
	if _, err := wrong.Decode(b); err == nil {
		t.Fatal("accepted wrong key")
	}
	s.Site = "AA"
	if _, err := codec.Encode(s); err == nil {
		t.Fatal("ignored frame budget")
	}
}
func TestLoopbackCancellation(t *testing.T) {
	terminal, _ := NewLoopbackTerminal(1)
	b := []byte{42}
	ctx := context.Background()
	if err := terminal.Submit(ctx, b); err != nil {
		t.Fatal(err)
	}
	b[0] = 0
	cancelled, cancel := context.WithCancel(ctx)
	cancel()
	if err := terminal.Submit(cancelled, b); !errors.Is(err, context.Canceled) {
		t.Fatal(err)
	}
	if _, err := terminal.Receive(cancelled); !errors.Is(err, context.Canceled) {
		t.Fatal(err)
	}
	got, err := terminal.Receive(ctx)
	if err != nil || got[0] != 42 {
		t.Fatal("frame ownership", err)
	}
}
