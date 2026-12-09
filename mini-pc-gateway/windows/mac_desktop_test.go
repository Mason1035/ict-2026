package main

import (
	"bytes"
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestDesktopTokenDiscovery(t *testing.T) {
	const token = "zfg_software_fixture"
	for _, tc := range []struct {
		name         string
		status       int
		site         string
		expectedSite string
		ok           bool
	}{
		{"only token", 200, "lab", "", true},
		{"expired token", 401, "", "", false},
		{"unbound token", 200, "", "", false},
		{"malformed site", 200, "bad/site", "", false},
		{"old saved binding", 200, "lab", "lab", true},
		{"binding changed", 200, "other", "lab", false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			server := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				if r.URL.Path != "/api/v1/edge/identity" || r.Method != "GET" || r.Header.Get("Authorization") != "Bearer "+token {
					t.Error("incorrect identity request")
				}
				w.WriteHeader(tc.status)
				_ = json.NewEncoder(w).Encode(map[string]any{"gateway_id": "mini", "site": tc.site, "permissions": []string{"upload"}})
			}))
			defer server.Close()
			var output bytes.Buffer
			err := identifyDesktop(context.Background(), server.Client(), server.URL+"/api/v1/edge/", config{Token: token, Site: tc.expectedSite}, &output)
			if (err == nil) != tc.ok {
				t.Fatalf("unexpected result: %v", err)
			}
			if !tc.ok && output.Len() != 0 {
				t.Fatal("returned identity after rejection")
			}
			if tc.ok {
				var identity map[string]any
				if json.Unmarshal(output.Bytes(), &identity) != nil || identity["site"] != "lab" || identity["gateway_id"] != "mini" || strings.Contains(output.String(), token) {
					t.Fatal("invalid desktop response")
				}
			}
		})
	}
}
