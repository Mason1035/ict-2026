package uplink

import (
	"context"
	"errors"
	"fmt"
	"net/http"
	"testing"
	"time"
)

func TestFailoverAndRecovery(t *testing.T) {
	primary, backup := new(http.Client), new(http.Client)
	pool, err := NewPool(time.Minute, Path{"ethernet", primary}, Path{"usb", backup})
	if err != nil {
		t.Fatal(err)
	}
	clock := time.Unix(1000, 0)
	pool.now = func() time.Time { return clock }
	var attempted []*http.Client
	var primaryErr, backupErr error
	call := func(ctx context.Context, c *http.Client) error {
		attempted = append(attempted, c)
		if c == primary {
			return primaryErr
		}
		return backupErr
	}
	run := func(wantPath string, wantErr error, want ...*http.Client) {
		t.Helper()
		attempted = nil
		path, err := pool.Do(context.Background(), call)
		if path != wantPath || !errors.Is(err, wantErr) || len(attempted) != len(want) {
			t.Fatalf("path=%q error=%v attempts=%d", path, err, len(attempted))
		}
		for i := range want {
			if want[i] != attempted[i] {
				t.Fatal("wrong order")
			}
		}
	}
	primaryErr = fmt.Errorf("dial: %w", ErrPathUnavailable)
	run("usb", nil, primary, backup)
	primaryErr = nil
	run("usb", nil, backup)
	clock = clock.Add(time.Minute)
	run("ethernet", nil, primary)
	denial := errors.New("HTTP 401")
	primaryErr = denial
	run("ethernet", denial, primary)
	primaryErr, backupErr = ErrPathUnavailable, ErrPathUnavailable
	run("", ErrPathUnavailable, primary, backup)
	run("", ErrPathUnavailable)
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	if _, err := pool.Do(ctx, call); !errors.Is(err, context.Canceled) {
		t.Fatal(err)
	}
}

// This example injects a dial failure without touching any OS interfaces.
func ExamplePool_Do() {
	wired, usb := new(http.Client), new(http.Client)
	pool, err := NewPool(30*time.Second, Path{Name: "Ethernet", Client: wired}, Path{Name: "USB", Client: usb})
	if err != nil {
		panic(err)
	}
	selected, err := pool.Do(context.Background(), func(ctx context.Context, client *http.Client) error {
		if client == wired {
			return ErrPathUnavailable
		}
		return nil
	})
	fmt.Println(selected, err)
	// Output: USB <nil>
}
