package satellite

import (
	"context"
	"errors"
)

// LoopbackTerminal is an in-memory terminal for local development. A consumer
// reads submitted frames using Receive. It does not model RF or provide storage.
type LoopbackTerminal struct{ frames chan []byte }

func NewLoopbackTerminal(capacity int) (*LoopbackTerminal, error) {
	if capacity < 1 {
		return nil, errors.New("loopback capacity must be positive")
	}
	return &LoopbackTerminal{frames: make(chan []byte, capacity)}, nil
}
func (t *LoopbackTerminal) Submit(ctx context.Context, b []byte) error {
	if err := ctx.Err(); err != nil {
		return err
	}
	select {
	case <-ctx.Done():
		return ctx.Err()
	case t.frames <- append([]byte(nil), b...):
		return nil
	}
}
func (t *LoopbackTerminal) Receive(ctx context.Context) ([]byte, error) {
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	select {
	case <-ctx.Done():
		return nil, ctx.Err()
	case b := <-t.frames:
		return b, nil
	}
}
