package uplink

import (
	"context"
	"encoding/binary"
	"errors"
	"fmt"
	"net"
	"net/http"
	"net/netip"
	"syscall"
	"time"

	"golang.org/x/sys/windows"
)

// WindowsIPv4Path binds outbound TCP sockets to a specific adapter. Pass the
// active ESP32 hotspot index separately so it cannot be selected as the uplink.
// The project's HTTPS endpoint has a literal IP; reject DNS and proxy fallback.
func WindowsIPv4Path(name string, hotspotIndex int) (Path, error) {
	if hotspotIndex <= 0 {
		return Path{}, errors.New("missing hotspot interface index")
	}
	nic, err := net.InterfaceByName(name)
	if err != nil {
		return Path{}, err
	}
	if nic.Index == hotspotIndex || nic.Flags&net.FlagLoopback != 0 {
		return Path{}, errors.New("local access interface cannot be an uplink")
	}
	return BoundWindowsIPv4Path(name, nic.Index)
}

// BoundWindowsIPv4Path takes the vetted index from adapter discovery. Only
// call this with an active upstream adapter, never the private hotspot side.
func BoundWindowsIPv4Path(name string, index int) (Path, error) {
	nic, err := net.InterfaceByName(name)
	if err != nil {
		return Path{}, err
	}
	if nic.Index != index || nic.Flags&net.FlagLoopback != 0 {
		return Path{}, errors.New("upstream adapter changed")
	}
	dialer := net.Dialer{Timeout: 4 * time.Second, Control: func(_, _ string, raw syscall.RawConn) error {
		// IP_UNICAST_IF takes the interface index as a DWORD in network byte order.
		var index [4]byte
		binary.BigEndian.PutUint32(index[:], uint32(nic.Index))
		const ipUnicastIF = 31
		var optErr error
		err := raw.Control(func(fd uintptr) {
			optErr = windows.SetsockoptInt(windows.Handle(fd), windows.IPPROTO_IP, ipUnicastIF, int(binary.NativeEndian.Uint32(index[:])))
		})
		if err != nil {
			return err
		}
		return optErr
	}}
	transport := &http.Transport{IdleConnTimeout: 30 * time.Second, TLSHandshakeTimeout: 5 * time.Second}
	transport.DialContext = func(ctx context.Context, _, address string) (net.Conn, error) {
		host, _, err := net.SplitHostPort(address)
		ip, parseErr := netip.ParseAddr(host)
		if err != nil || parseErr != nil || !ip.Is4() {
			return nil, errors.New("bound uplink requires a literal IPv4 destination")
		}
		current, err := net.InterfaceByName(name)
		if err != nil || current.Index != nic.Index || current.Flags&net.FlagUp == 0 {
			return nil, fmt.Errorf("%w: adapter changed or down", ErrPathUnavailable)
		}
		conn, err := dialer.DialContext(ctx, "tcp4", address)
		if err != nil {
			return nil, fmt.Errorf("%w: %w", ErrPathUnavailable, err)
		}
		return conn, err
	}
	client := &http.Client{Transport: transport, Timeout: 12 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	return Path{Name: name, Client: client}, nil
}
