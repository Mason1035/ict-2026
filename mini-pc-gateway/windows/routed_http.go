package main

import (
	"context"
	"errors"
	"fmt"
	"net"
	"net/http"
	"net/netip"
	"net/url"
	"sort"
	"strings"
	"syscall"

	"ict2026/windows-gateway/uplink"
)

// Each request has one outcome. Pool retries happen before returning a
// response; the existing uploader still validates each durable receipt itself.
type routedHTTP struct {
	selectPool func() (*uplink.Pool, error)
	report     func(operation, path, state string)
}

func (r *routedHTTP) RoundTrip(req *http.Request) (*http.Response, error) {
	if req.Body != nil {
		defer req.Body.Close()
	}
	var res *http.Response
	op := req.URL.Path[strings.LastIndex(req.URL.Path, "/")+1:]
	state := "无可用链路"
	path := ""
	defer func() { r.report(op, path, state) }()
	pool, err := r.selectPool()
	if err != nil {
		return nil, err
	}
	path, err = pool.Do(req.Context(), func(ctx context.Context, c *http.Client) error {
		attempt := req.Clone(ctx)
		if req.Body != nil {
			if req.GetBody == nil {
				return errors.New("cloud request must have a replayable body")
			}
			body, err := req.GetBody()
			if err != nil {
				return err
			}
			attempt.Body = body
		}
		response, err := c.Do(attempt)
		if err != nil {
			if ctx.Err() == nil && networkFailure(err) {
				return fmt.Errorf("%w: %w", uplink.ErrPathUnavailable, err)
			}
			return err
		}
		res = response
		return nil
	})
	if err != nil {
		if path != "" {
			state = "请求失败"
		}
		return nil, err
	}
	state = fmt.Sprintf("HTTP %d", res.StatusCode)
	return res, nil
}

func networkFailure(err error) bool {
	var timed net.Error
	return errors.Is(err, syscall.ECONNRESET) || errors.Is(err, syscall.ENETUNREACH) || errors.Is(err, syscall.EHOSTUNREACH) || errors.Is(err, syscall.EPIPE) || (errors.As(err, &timed) && timed.Timeout())
}

type adapter struct {
	index       int
	name        string
	guid        string
	metric      uint32
	kind        uint32
	cellularUSB bool
}

func (a adapter) priority() int {
	if a.cellularUSB {
		return 2
	}
	switch a.kind {
	case 6:
		return 0
	case 71:
		return 1
	case 243, 244:
		return 2
	default:
		return 3
	}
}
func orderAdapters(a []adapter) {
	sort.Slice(a, func(i, j int) bool {
		x, y := a[i], a[j]
		if x.priority() != y.priority() {
			return x.priority() < y.priority()
		}
		if x.metric != y.metric {
			return x.metric < y.metric
		}
		return x.index < y.index
	})
}

func defaultPath(server string) bool {
	u, err := url.Parse(server)
	if err != nil {
		return true
	}
	ip, err := netip.ParseAddr(u.Hostname())
	return err != nil || !ip.Is4()
}
