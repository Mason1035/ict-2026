//go:build !windows

package main

import "net/http"

func fieldHTTP(_ string, client *http.Client, _ func(string, string, string)) *http.Client {
	return client
}
