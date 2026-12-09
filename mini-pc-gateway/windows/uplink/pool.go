// Package uplink selects an ordered terrestrial path for an idempotent cloud
// operation. MQTT listeners and satellite summaries have separate lifecycles.
package uplink

import (
	"context"
	"errors"
	"fmt"
	"net/http"
	"sync"
	"time"
)

var ErrPathUnavailable = errors.New("uplink path unavailable")

// Path.Client must use the specified uplink. A transport may wrap
// ErrPathUnavailable when a connection cannot be established on that path.
type Path struct {
	Name   string
	Client *http.Client
}

type Pool struct {
	paths    []Path
	cooldown time.Duration
	mu       sync.Mutex
	retryAt  []time.Time
	now      func() time.Time
}

// NewPool takes paths in preference order. The same pool may be reused by
// different goroutines. The caller owns the clients and their idle connections.
func NewPool(cooldown time.Duration, paths ...Path) (*Pool, error) {
	if len(paths) == 0 || cooldown <= 0 {
		return nil, errors.New("provide at least one path and a positive cooldown")
	}
	seen := make(map[string]bool)
	for _, p := range paths {
		if p.Name == "" || p.Client == nil || seen[p.Name] {
			return nil, errors.New("each path needs a unique name and a client")
		}
		seen[p.Name] = true
	}
	return &Pool{paths: append([]Path(nil), paths...), cooldown: cooldown, retryAt: make([]time.Time, len(paths)), now: time.Now}, nil
}

// Do attempts the operation in preference order, switching only on a path
// error. Build a fresh request in each attempt. Returning nil must mean that
// the caller has checked the application's required response or receipt.
// No eligible path leaves the decision to retry with the queue owner.
func (p *Pool) Do(ctx context.Context, operation func(context.Context, *http.Client) error) (string, error) {
	if operation == nil {
		return "", errors.New("missing cloud operation")
	}
	var failures []error
	for i, path := range p.paths {
		if err := ctx.Err(); err != nil {
			return "", err
		}
		p.mu.Lock()
		cooling := p.now().Before(p.retryAt[i])
		p.mu.Unlock()
		if cooling {
			continue
		}
		err := operation(ctx, path.Client)
		if ctx.Err() != nil {
			return path.Name, ctx.Err()
		}
		if !errors.Is(err, ErrPathUnavailable) {
			return path.Name, err
		}
		p.mu.Lock()
		p.retryAt[i] = p.now().Add(p.cooldown)
		p.mu.Unlock()
		failures = append(failures, fmt.Errorf("%s: %w", path.Name, err))
	}
	if len(failures) == 0 {
		return "", fmt.Errorf("all paths are cooling down: %w", ErrPathUnavailable)
	}
	return "", errors.Join(failures...)
}
