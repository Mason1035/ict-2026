package main

import (
	"crypto/hmac"
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"fmt"
	"regexp"
	"strings"
)

// Initialized by the private build input. A checkout with no profile cannot serve devices.
type fieldCredentials struct{ user, password, pairing string }

var fleet fieldCredentials
var fieldDevice = regexp.MustCompile(`^N01-[0-9a-f]{12}$`)
var labelDigits = regexp.MustCompile(`^[0-9]{8}$`)

func digest(key []byte, message string) []byte {
	h := hmac.New(sha256.New, key)
	h.Write([]byte(message))
	return h.Sum(nil)
}
func (f fieldCredentials) ready() bool {
	key, err := hex.DecodeString(f.pairing)
	return err == nil && len(key) == 32 && f.user != "" && f.password != ""
}
func (f fieldCredentials) deviceFromClient(client string) (hardware, device string, valid bool) {
	hardware, rest, _ := strings.Cut(client, ".")
	tag, device, ok := strings.Cut(rest, ".")
	if !ok || !fieldDevice.MatchString(hardware) || !segment.MatchString(device) || len(tag) != 32 {
		return "", "", false
	}
	key, err := hex.DecodeString(f.pairing)
	if err != nil || len(key) != 32 {
		return "", "", false
	}
	authKey := hex.EncodeToString(digest(key, "node-auth-v1"))
	want := hex.EncodeToString(digest([]byte(authKey), "mqtt-id-v1/"+hardware+"/"+device)[:16])
	return hardware, device, hmac.Equal([]byte(want), []byte(tag))
}
func (f fieldCredentials) codeMatches(id, code string) bool {
	key, err := hex.DecodeString(f.pairing)
	if err != nil || len(key) != 32 || !fieldDevice.MatchString(id) || !labelDigits.MatchString(code) {
		return false
	}
	d := digest(key, "label-v1/"+id)
	expected := fmt.Sprintf("%08d", binary.BigEndian.Uint32(d)%100000000)
	return hmac.Equal([]byte(expected), []byte(code))
}
