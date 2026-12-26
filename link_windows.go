//go:build windows

package main

import (
	"os"
	"syscall"
)

func isReparse(fi os.FileInfo) bool {
	if d, ok := fi.Sys().(*syscall.Win32FileAttributeData); ok {
		return d.FileAttributes&0x400 != 0
	}
	return false
}
