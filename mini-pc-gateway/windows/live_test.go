package main

import (
	"bufio"
	"context"
	"net/http"
	"os"
	"strings"
	"testing"
	"time"
)

// The cross-process interoperability test starts a real MQTT listener and the production uploader.
func TestEdgeHarness(t *testing.T) {
	dir := os.Getenv("ICT_TEST_STORE")
	if dir == "" {
		t.Skip("requires integration harness")
	}
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()

	err := start(ctx, config{User: "bench", Password: "local-only", Token: os.Getenv("ICT_TEST_KEY"), Gateway: os.Getenv("ICT_TEST_GATEWAY"), Site: os.Getenv("ICT_TEST_SITE")}, dir, os.Getenv("ICT_TEST_MQTT"), os.Getenv("ICT_TEST_URL"), &http.Client{Timeout: 2 * time.Second}, controls{os.Stdin, os.Stdout})
	if err != nil {
		t.Fatal(err)
	}
}
func TestConfiguredPublicProbe(t *testing.T) {
	if os.Getenv("ICT_TEST_PUBLIC_PROBE") != "yes" {
		t.Skip("uses a private token on stdin")
	}
	s, err := bufio.NewReader(os.Stdin).ReadString('\n')
	if err != nil {
		t.Fatal(err)
	}
	if err = checkCloud(&http.Client{Timeout: 12 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}, strings.TrimSpace(s)); err != nil {
		t.Fatal(err)
	}
}
