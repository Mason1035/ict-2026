//go:build !windows

package main

import "errors"

func protect([]byte) ([]byte, error) {
	return nil, errors.New("credential setup requires Windows DPAPI")
}
func unprotect([]byte) ([]byte, error) {
	return nil, errors.New("credential setup requires Windows DPAPI")
}
