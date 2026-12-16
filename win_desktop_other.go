//go:build !windows

package main

import (
	"os/exec"
	"runtime"
)

func hideWindowCmd(cmd *exec.Cmd) {
	// No-op on macOS/Linux
}

func openDesktopAppWindow(ctrlURL string) (*exec.Cmd, func()) {
	openURLInBrowser(ctrlURL)
	return nil, func() {}
}

func openURLInBrowser(targetURL string) {
	if runtime.GOOS == "darwin" {
		_ = exec.Command("open", targetURL).Start()
	} else {
		_ = exec.Command("xdg-open", targetURL).Start()
	}
}
