//go:build !windows

package main

import (
	"os"
	"path/filepath"
)

func withCaptureLock(root string, fn func() error) error {
	lockPath := filepath.Join(root, ".agency-capture.lock")
	f, err := os.OpenFile(lockPath, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0o600)
	if err != nil {
		if !os.IsExist(err) {
			return errUnsafe
		}
	}
	if f != nil {
		f.Close()
		defer os.Remove(lockPath)
	}
	return fn()
}
