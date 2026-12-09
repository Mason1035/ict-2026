package main

import (
	"bytes"
	"context"
	"errors"
	"ict2026/windows-gateway/uplink"
	"io"
	"net/http"
	"slices"
	"testing"
	"time"
)

type httpStub func(*http.Request) (*http.Response, error)

func (f httpStub) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }

func TestCloudRoutes(t *testing.T) {
	for _, op := range []string{"identity", "telemetry", "heartbeat"} {
		for _, status := range []int{0, 200, 401, 503} {
			t.Run(op+"/"+http.StatusText(status), func(t *testing.T) {
				const payload = "test payload"
				var attempts []string
				makePath := func(name string, status int) uplink.Path {
					tr := httpStub(func(r *http.Request) (*http.Response, error) {
						attempts = append(attempts, name)
						if r.Header.Get("Authorization") != "Bearer fixture" {
							t.Fatal("missing auth")
						}
						if r.Body != nil {
							b, err := io.ReadAll(r.Body)
							r.Body.Close()
							if err != nil || string(b) != payload {
								t.Fatal("request body not replayed")
							}
						}
						if status == 0 {
							return nil, uplink.ErrPathUnavailable
						}
						return &http.Response{StatusCode: status, Body: io.NopCloser(bytes.NewBufferString("response")), Header: make(http.Header)}, nil
					})
					return uplink.Path{Name: name, Client: &http.Client{Transport: tr}}
				}
				pool, err := uplink.NewPool(time.Minute, makePath("Ethernet", status), makePath("USB", 200))
				if err != nil {
					t.Fatal(err)
				}
				a := new(admissions)
				r := routedHTTP{func() (*uplink.Pool, error) { return pool, nil }, a.recordRoute}
				req, err := http.NewRequest("POST", "https://example.test/api/v1/edge/"+op, bytes.NewBufferString(payload))
				if err != nil {
					t.Fatal(err)
				}
				req.Header.Set("Authorization", "Bearer fixture")
				res, err := r.RoundTrip(req)
				if err != nil {
					t.Fatal(err)
				}
				defer res.Body.Close()
				want := []string{"Ethernet"}
				expected := status
				if status == 0 {
					want = append(want, "USB")
					expected = 200
				}
				if res.StatusCode != expected || !slices.Equal(attempts, want) || a.routes[op].Path != want[len(want)-1] || a.routes[op].At.IsZero() {
					t.Fatal("incorrect route", attempts, a.routes)
				}
			})
		}
	}
}
func TestRouteSelection(t *testing.T) {
	a := []adapter{{kind: 243, index: 1}, {kind: 6, cellularUSB: true, index: 2}, {kind: 71, index: 3}, {kind: 6, index: 4}}
	orderAdapters(a)
	if a[0].index != 4 || a[1].index != 3 {
		t.Fatal(a)
	}
	if defaultPath("https://192.0.2.1/telemetry") || !defaultPath("https://example.test/telemetry") || !defaultPath("https://[::1]/telemetry") {
		t.Fatal("wrong routing mode")
	}
	if networkFailure(context.Canceled) || networkFailure(errors.New("certificate error")) {
		t.Fatal("unexpected path failure")
	}
}
