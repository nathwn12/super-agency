//go:build !windows

package main

import "os"

func isReparse(fi os.FileInfo) bool { return false }
