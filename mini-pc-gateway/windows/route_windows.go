package main

import (
	"errors"
	"net/http"
	"slices"
	"strconv"
	"strings"
	"sync"
	"time"
	"unsafe"

	"golang.org/x/sys/windows"
	"ict2026/windows-gateway/uplink"
)

// The hotspot's private interface has no upstream gateway. Also explicitly
// exclude Wi-Fi Direct virtual adapters even if Windows gives one a route.
func discoverAdapters() ([]adapter, error) {
	size := uint32(15000)
	for {
		buf := make([]byte, size)
		first := (*windows.IpAdapterAddresses)(unsafe.Pointer(&buf[0]))
		err := windows.GetAdaptersAddresses(windows.AF_INET, windows.GAA_FLAG_INCLUDE_GATEWAYS, 0, first, &size)
		if errors.Is(err, windows.ERROR_BUFFER_OVERFLOW) && size > uint32(len(buf)) {
			continue
		}
		if err != nil {
			return nil, err
		}
		var found []adapter
		if size == 0 {
			return found, nil
		}
		for n := first; n != nil; n = n.Next {
			desc := strings.ToLower(windows.UTF16PtrToString(n.Description))
			if n.OperStatus != windows.IfOperStatusUp || n.IfIndex == 0 || n.FirstUnicastAddress == nil || n.IfType == windows.IF_TYPE_SOFTWARE_LOOPBACK || strings.Contains(desc, "wi-fi direct virtual") {
				continue
			}
			hasGateway := false
			for g := n.FirstGatewayAddress; g != nil; g = g.Next {
				if ip := g.Address.IP().To4(); ip != nil && !ip.IsUnspecified() {
					hasGateway = true
					break
				}
			}
			if !hasGateway {
				continue
			}
			usb := strings.Contains(desc, "rndis") || strings.Contains(desc, "remote ndis") || strings.Contains(desc, "mobile broadband")
			found = append(found, adapter{int(n.IfIndex), windows.UTF16PtrToString(n.FriendlyName), windows.BytePtrToString(n.AdapterName), n.Ipv4Metric, n.IfType, usb})
		}
		orderAdapters(found)
		return found, nil
	}
}

type windowsRoutes struct {
	mu       sync.Mutex
	until    time.Time
	adapters []adapter
	paths    []uplink.Path
	pool     *uplink.Pool
	err      error
}

func (r *windowsRoutes) selectPool() (*uplink.Pool, error) {
	r.mu.Lock()
	defer r.mu.Unlock()
	if time.Now().Before(r.until) {
		return r.pool, r.err
	}
	r.until = time.Now().Add(3 * time.Second)
	adapters, err := discoverAdapters()
	if err == nil && len(adapters) == 0 {
		err = errors.New("没有带 IPv4 网关的活动上行网卡")
	}
	if err == nil && slices.Equal(adapters, r.adapters) && r.pool != nil {
		return r.pool, nil
	}
	for _, p := range r.paths {
		p.Client.CloseIdleConnections()
	}
	r.paths = nil
	r.pool = nil
	r.adapters = nil
	r.err = err
	if err != nil {
		return nil, err
	}
	for _, a := range adapters {
		path, err := uplink.BoundWindowsIPv4Path(a.name, a.index)
		if err != nil {
			continue
		}
		path.Name = a.name + " (#" + strconv.Itoa(a.index) + ")"
		r.paths = append(r.paths, path)
	}
	r.pool, r.err = uplink.NewPool(30*time.Second, r.paths...)
	if len(r.paths) == len(adapters) {
		r.adapters = adapters
	}
	return r.pool, r.err
}
func fieldHTTP(server string, base *http.Client, report func(string, string, string)) *http.Client {
	r := new(windowsRoutes)
	selectPool := r.selectPool
	if defaultPath(server) {
		pool, _ := uplink.NewPool(30*time.Second, uplink.Path{Name: "系统路由（自定义服务器）", Client: base})
		selectPool = func() (*uplink.Pool, error) { return pool, nil }
	}
	return &http.Client{Transport: &routedHTTP{selectPool, report}, CheckRedirect: base.CheckRedirect}
}
