//go:build windows

package main

import (
	"crypto/sha256"
	"encoding/hex"
	"path/filepath"
	"strings"
	"syscall"
	"unsafe"
)

var (
	kernel32        = syscall.NewLazyDLL("kernel32.dll")
	procCreateMutex = kernel32.NewProc("CreateMutexW")
	procWaitObject  = kernel32.NewProc("WaitForSingleObject")
	procReleaseMutx = kernel32.NewProc("ReleaseMutex")
	procCloseHandle = kernel32.NewProc("CloseHandle")
)

func withCaptureLock(root string, fn func() error) error {
	abs, err := filepath.Abs(root)
	if err != nil {
		abs = root
	}
	sum := sha256.Sum256([]byte(strings.ToLower(abs)))
	name := "Local\\agency-capture-" + hex.EncodeToString(sum[:])[:32]
	p, err := syscall.UTF16PtrFromString(name)
	if err != nil {
		return errUnsafe
	}
	h, _, callErr := procCreateMutex.Call(0, 0, uintptr(unsafe.Pointer(p)))
	if h == 0 {
		_ = callErr
		return errUnsafe
	}
	r, _, _ := procWaitObject.Call(h, 0xFFFFFFFF)
	if r != 0 && r != 0x80 {
		procCloseHandle.Call(h)
		return errUnsafe
	}
	defer func() {
		procReleaseMutx.Call(h)
		procCloseHandle.Call(h)
	}()
	return fn()
}
